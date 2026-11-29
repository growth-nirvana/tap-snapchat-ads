"""The aria branch: ad accounts of organizations given by id, ad_account_ids, ad stats per ad
account (breakdown=ad), every record written, account-local days, end_date."""
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

import singer
from dateutil import tz

from tap_snapchat_ads import maybe_parse_ad_account_ids
from tap_snapchat_ads import streams as streams_mod
from tap_snapchat_ads.discover import discover
from tap_snapchat_ads.streams import SnapchatAds
from tap_snapchat_ads.sync import sync

ORG = "org-1"
ACCOUNTS = [
    {"id": "acct-1", "name": "One", "timezone": "America/New_York", "status": "ACTIVE", "organization_id": ORG},
    {"id": "acct-2", "name": "Two", "timezone": "America/Los_Angeles", "status": "ACTIVE", "organization_id": ORG},
]


def catalog(selected):
    cat = discover()
    for entry in cat.streams:
        on = entry.tap_stream_id in selected
        for m in entry.metadata:
            m["metadata"]["selected"] = on
    return cat


def day_series(start_days, ad_id):
    return [
        {
            "start_time": f"2026-03-0{d}T00:00:00.000-05:00",
            "end_time": f"2026-03-0{d + 1}T00:00:00.000-05:00",
            "stats": {"spend": 1000000 * d, "impressions": 10 * d, "swipes": d},
        }
        for d in start_days
    ]


class FakeClient:
    base_url = "https://adsapi.snapchat.com/v1"

    def __init__(self):
        self.calls = []

    def get(self, url, endpoint=None, **kwargs):
        parsed = urlparse(url)
        path = parsed.path.replace("/v1/", "", 1)
        self.calls.append((path, parse_qs(parsed.query)))
        if path == "me/organizations":
            return {"request_status": "SUCCESS", "organizations": [{"sub_request_status": "SUCCESS", "organization": {"id": ORG, "updated_at": "2026-01-01T00:00:00.000Z"}}]}
        if path == f"organizations/{ORG}":
            return {"request_status": "SUCCESS", "organizations": [{"sub_request_status": "SUCCESS", "organization": {"id": ORG, "updated_at": "2026-01-01T00:00:00.000Z"}}]}
        if path == f"organizations/{ORG}/adaccounts":
            return {
                "request_status": "SUCCESS",
                "adaccounts": [{"sub_request_status": "SUCCESS", "adaccount": {**a, "updated_at": "2026-01-01T00:00:00.000Z"}} for a in ACCOUNTS],
            }
        if path.startswith("adaccounts/") and path.endswith("/stats"):
            account = path.split("/")[1]
            return {
                "request_status": "SUCCESS",
                "timeseries_stats": [
                    {
                        "sub_request_status": "SUCCESS",
                        "timeseries_stat": {
                            "id": account,
                            "type": "AD_ACCOUNT",
                            "start_time": "2026-03-01T00:00:00.000-05:00",
                            "end_time": "2026-03-31T00:00:00.000-04:00",
                            "breakdown_stats": {
                                "ad": [
                                    {"id": f"{account}-ad-1", "type": "AD", "granularity": "DAY", "start_time": "2026-03-01T00:00:00.000-05:00", "end_time": "2026-03-31T00:00:00.000-04:00", "timeseries": day_series([1, 2], f"{account}-ad-1")},
                                    {"id": f"{account}-ad-2", "type": "AD", "granularity": "DAY", "start_time": "2026-03-01T00:00:00.000-05:00", "end_time": "2026-03-31T00:00:00.000-04:00", "timeseries": day_series([3], f"{account}-ad-2")},
                                ]
                            },
                        },
                    }
                ],
            }
        if path.startswith("adaccounts/") and path.endswith("/ads"):
            account = path.split("/")[1]
            # One ad updated long before the bookmark: still written (read whole every run).
            ads = [{"sub_request_status": "SUCCESS", "ad": {"id": f"{account}-ad-1", "ad_squad_id": "sq", "name": "Ad", "updated_at": "2020-01-01T00:00:00.000Z"}}]
            if parse_qs(parsed.query).get("read_deleted_entities") == ["true"]:
                ads += [
                    # Deleted on 2026-03-04, within the window: its stats are read on its own.
                    {"sub_request_status": "SUCCESS", "ad": {"id": f"{account}-gone", "deleted": True, "created_at": "2026-02-20T00:00:00.000Z", "updated_at": "2026-03-04T12:00:00.000Z"}},
                    # Deleted long before the window (beyond the attribution lookback): not read.
                    {"sub_request_status": "SUCCESS", "ad": {"id": f"{account}-old", "deleted": True, "created_at": "2025-01-01T00:00:00.000Z", "updated_at": "2025-02-01T00:00:00.000Z"}},
                ]
            return {"request_status": "SUCCESS", "ads": ads}
        if path.startswith("ads/") and path.endswith("/stats"):
            ad = path.split("/")[1]
            return {"request_status": "SUCCESS", "timeseries_stats": [{"sub_request_status": "SUCCESS", "timeseries_stat": {
                "id": ad, "type": "AD", "granularity": "DAY", "start_time": "2026-03-01T00:00:00.000-05:00", "end_time": "2026-03-11T00:00:00.000-04:00",
                "timeseries": [{"start_time": "2026-03-04T00:00:00.000-05:00", "end_time": "2026-03-05T00:00:00.000-05:00", "stats": {"spend": 349131, "impressions": 37, "swipes": 0}}]}}]}
        raise AssertionError(f"unexpected call {path}")


class AriaSyncTest(unittest.TestCase):
    def setUp(self):
        streams_mod.SEEN_AD_ACCOUNTS.clear()
        SnapchatAds._deleted_ads = {}
        # Class-level params are shared between runs; start each test clean.
        for cls in streams_mod.STREAMS.values():
            cls.params.pop("start_time", None)
            cls.params.pop("end_time", None)

    def run_sync(self, config, selected, state=None):
        written = []
        client = FakeClient()
        with mock.patch.object(SnapchatAds, "write_record", lambda self, stream, record, time_extracted: written.append((stream, record))), \
                mock.patch("singer.write_schema"), mock.patch("singer.write_state"), \
                mock.patch("tap_snapchat_ads.streams.utils.now", return_value=singer.utils.strptime_to_utc("2026-03-10T12:00:00Z")):
            sync(client, {"start_date": "2026-03-01T00:00:00Z", **config}, catalog(selected), state if state is not None else {})
        return written, client

    def test_org_id_alone_lists_its_ad_accounts(self):
        # Upstream returned no ad accounts for an organization given as a plain id.
        written, client = self.run_sync({"org_account_ids": [ORG]}, {"ad_accounts"})
        self.assertEqual([r["id"] for s, r in written if s == "ad_accounts"], ["acct-1", "acct-2"])
        self.assertIn((f"organizations/{ORG}/adaccounts"), [p for p, _ in client.calls])

    def test_ad_account_ids_limit_the_accounts(self):
        written, client = self.run_sync({"ad_account_ids": ["acct-2"]}, {"ad_accounts", "ad_stats_daily"})
        self.assertEqual({r["ad_account_id"] for s, r in written}, {"acct-2"})
        self.assertNotIn("adaccounts/acct-1/stats", [p for p, _ in client.calls])

    def test_missing_ad_account_fails_the_run(self):
        with self.assertRaisesRegex(RuntimeError, "acct-9"):
            self.run_sync({"ad_account_ids": ["acct-1", "acct-9"]}, {"ad_accounts"})

    def test_ad_stats_come_per_account_by_ad_breakdown(self):
        written, client = self.run_sync({"ad_account_ids": ["acct-1"]}, {"ad_stats_daily"})
        rows = [r for s, r in written if s == "ad_stats_daily" and r["id"] != "acct-1-gone"]
        self.assertEqual(
            sorted((r["id"], r["date"], r["spend"]) for r in rows),
            [("acct-1-ad-1", "2026-03-01", 1000000), ("acct-1-ad-1", "2026-03-02", 2000000), ("acct-1-ad-2", "2026-03-03", 3000000)],
        )
        # Each row keeps its own day, not the window's, and carries its ad account.
        self.assertTrue(all(r["ad_account_id"] == "acct-1" and r["type"] == "AD" for r in rows))
        self.assertEqual({r["start_time"] for r in rows}, {"2026-03-01T05:00:00.000000Z", "2026-03-02T05:00:00.000000Z", "2026-03-03T05:00:00.000000Z"})
        stats_calls = [q for p, q in client.calls if p == "adaccounts/acct-1/stats"]
        self.assertEqual(len(stats_calls), 1)
        self.assertEqual(stats_calls[0]["breakdown"], ["ad"])
        self.assertEqual(stats_calls[0]["granularity"], ["DAY"])
        # start_date's own day at the account's midnight, to the end of the account's today.
        self.assertEqual(stats_calls[0]["start_time"], ["2026-03-01T05:00:00Z"])
        self.assertEqual(stats_calls[0]["end_time"], ["2026-03-11T04:00:00Z"])

    def test_deleted_ads_keep_their_stats(self):
        # breakdown=ad leaves deleted ads out; each deleted ad that could have stats in the window
        # is read on its own (ads/{id}/stats), with its ad account and day.
        written, client = self.run_sync({"ad_account_ids": ["acct-1"]}, {"ad_stats_daily"})
        gone = [r for s, r in written if s == "ad_stats_daily" and r["id"] == "acct-1-gone"]
        self.assertEqual([(r["date"], r["spend"], r["impressions"], r["ad_account_id"]) for r in gone], [("2026-03-04", 349131, 37, "acct-1")])
        paths = [p for p, _ in client.calls]
        self.assertIn("ads/acct-1-gone/stats", paths)
        self.assertNotIn("ads/acct-1-old/stats", paths)
        q = [q for p, q in client.calls if p == "ads/acct-1-gone/stats"][0]
        self.assertNotIn("breakdown", q)
        self.assertEqual(q["granularity"], ["DAY"])

    def test_ads_list_their_deleted_ones(self):
        written, client = self.run_sync({"ad_account_ids": ["acct-1"]}, {"ads"})
        self.assertEqual({r["id"]: r.get("deleted") for s, r in written if s == "ads"}, {"acct-1-ad-1": None, "acct-1-gone": True, "acct-1-old": True})
        self.assertEqual([q.get("read_deleted_entities") for p, q in client.calls if p == "adaccounts/acct-1/ads"], [["true"]])

    def test_end_date_bounds_the_last_window(self):
        _, client = self.run_sync({"ad_account_ids": ["acct-2"], "end_date": "2026-03-05"}, {"ad_stats_daily"})
        q = [q for p, q in client.calls if p == "adaccounts/acct-2/stats"][0]
        self.assertEqual(q["start_time"], ["2026-03-01T08:00:00Z"])
        self.assertEqual(q["end_time"], ["2026-03-06T08:00:00Z"])

    def test_end_date_never_skips_the_ad_accounts(self):
        # A history chunk ending before the ad accounts' last update still lists them (staging run
        # 7ef2031b: the org's ad_accounts bookmark was after end_date, so none were listed).
        state = {"bookmarks": {"ad_accounts": {"updated_at(parent_organization_id:org-1)": "2026-03-09T00:00:00Z"}}}
        written, client = self.run_sync({"ad_account_ids": ["acct-1"], "end_date": "2026-03-02"}, {"ad_stats_daily"}, state)
        self.assertEqual({r["ad_account_id"] for s, r in written}, {"acct-1"})
        q = [q for p, q in client.calls if p == "adaccounts/acct-1/stats"][0]
        self.assertEqual(q["end_time"], ["2026-03-03T05:00:00Z"])

    def test_records_older_than_the_bookmark_are_written(self):
        state = {"bookmarks": {"ads": {"updated_at(parent_ad_account_id:acct-1)": "2026-03-01T00:00:00Z"}}}
        written, _ = self.run_sync({"ad_account_ids": ["acct-1"]}, {"ads"}, state)
        self.assertIn("acct-1-ad-1", [r["id"] for s, r in written if s == "ads"])

    def test_lookback_days_rereads_recent_days(self):
        state = {"bookmarks": {"ad_stats_daily": {"end_time(parent_ad_account_id:acct-1)": "2026-03-10T04:00:00Z"}}}
        _, client = self.run_sync({"ad_account_ids": ["acct-1"], "lookback_days": 3}, {"ad_stats_daily"}, state)
        q = [q for p, q in client.calls if p == "adaccounts/acct-1/stats"][0]
        self.assertEqual(q["start_time"], ["2026-03-07T05:00:00Z"])


class HelpersTest(unittest.TestCase):
    def test_ad_account_ids_forms(self):
        for value, expected in [("a, b", ["a", "b"]), ('["a","b"]', ["a", "b"]), (["a"], ["a"]), (None, []), ("", [])]:
            config = {"ad_account_ids": value}
            maybe_parse_ad_account_ids(config)
            self.assertEqual(config["ad_account_ids"], expected)

    def test_local_midnight(self):
        from datetime import date
        self.assertEqual(SnapchatAds.local_midnight(date(2026, 3, 8), tz.gettz("America/New_York")), "2026-03-08T05:00:00Z")
        self.assertEqual(SnapchatAds.local_midnight(date(2026, 3, 9), tz.gettz("America/New_York")), "2026-03-09T04:00:00Z")
        self.assertEqual(SnapchatAds.local_midnight(date(2026, 6, 1), tz.gettz("Europe/London")), "2026-05-31T23:00:00Z")


if __name__ == "__main__":
    unittest.main()
