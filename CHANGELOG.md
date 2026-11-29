# Changelog

## 0.3.2 (aria branch, v0.3.0-aria.3)
  * Deleted ads keep their stats: `breakdown=ad` leaves them out, so each deleted ad that could have stats in a window is read with `ads/{id}/stats` (logged `DELETED AD STATS`)
  * campaigns, ad_squads and ads list deleted ones too (`read_deleted_entities=true`, `deleted: true`)

## 0.3.1 (aria branch, v0.3.0-aria.2)
  * `end_date` bounds only the stats windows: an entity stream whose bookmark was after it (an org's ad accounts) was skipped, with every ad account under it

## 0.3.0 (aria branch, v0.3.0-aria.1)
  * Organizations given by id alone (`org_account_ids` as ids) sync all their ad accounts; before, they synced none, so no campaign, ad squad, ad or stats either
  * `org_account_ids` is optional (default: every organization of the sign-in); `ad_account_ids` limits the run to those ad accounts and fails it when one isn't found
  * `ad_stats_daily` reads each ad account once per 30-day window with `breakdown=ad` (was one call per ad per window); rows carry `ad_account_id` and `date` (the ad account's day)
  * Every record the API returns is written (entity streams whole; a re-read stats window whole), not only those after the bookmark
  * Daily windows start and end on the ad account's midnights; `end_date` and `lookback_days` config

## 0.2.0
  * Handle `org_account_ids` config property as list or json-encoded string [#30](https://github.com/singer-io/tap-snapchat-ads/pull/30)

## 0.1.4
  * Bumps requests package [#27](https://github.com/singer-io/tap-snapchat-ads/pull/27)

## 0.1.3
  * Uses tz.gettz instead of pytz.timezone to deal with dst issues #[28](https://github.com/singer-io/tap-snapchat-ads/pull/28)

## 0.1.2
  * Fall back to default values for un-configured optional params [#25](https://github.com/singer-io/tap-snapchat-ads/pull/25)
  * Fixes following issues [#26](https://github.com/singer-io/tap-snapchat-ads/pull/26)
    * `End time should be after start time` error
    *  URL creation using `urlencode`

## 0.1.1
  * Added mechanism to extract data for selected profiles [#22](https://github.com/singer-io/tap-snapchat-ads/pull/22)

## 0.1.0
  * Dict based to class based refactoring [#13](https://github.com/singer-io/tap-snapchat-ads/pull/13)
  * Add retry mechanism and error logging [#14](https://github.com/singer-io/tap-snapchat-ads/pull/14)
  * Fix bookmark strategy [#16](https://github.com/singer-io/tap-snapchat-ads/pull/16)
  * Fix replication key for the roles stream [#17](https://github.com/singer-io/tap-snapchat-ads/pull/17)
  * Fix record write for parent of grand child stream [#19](https://github.com/singer-io/tap-snapchat-ads/pull/19)
  * Add tap-tester tests for better test coverage [#15] (https://github.com/singer-io/tap-snapchat-ads/pull/15)
  * Implement Request Timeout [#12] (https://github.com/singer-io/tap-snapchat-ads/pull/12)

## 0.0.3
  * Always send the timezone as UTC [#5](https://github.com/singer-io/tap-snapchat-ads/pull/5)

## 0.0.2
  * Adjust bookmarking strategy in `sync.py`. Incorporate code-review feedback. Add `tap-tester` tests and `.circleci`.

## 0.0.1
  * Initial commit
