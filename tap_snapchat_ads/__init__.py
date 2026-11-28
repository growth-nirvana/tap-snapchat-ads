#!/usr/bin/env python3

import sys
import json
import argparse
import singer
from singer import metadata, utils
from tap_snapchat_ads.client import SnapchatClient
from tap_snapchat_ads.discover import discover
from tap_snapchat_ads.sync import sync as _sync

LOGGER = singer.get_logger()

REQUIRED_CONFIG_KEYS = [
    'client_id',
    'client_secret',
    'refresh_token',
    'start_date',
    'user_agent',
]

def do_discover():

    LOGGER.info('Starting discover')
    catalog = discover()
    json.dump(catalog.to_dict(), sys.stdout, indent=2)
    LOGGER.info('Finished discover')

def maybe_parse_org_account_ids(config):
    """Parses org_account_ids from a JSON string or a comma-separated string."""
    value = config.get("org_account_ids")
    if isinstance(value, str):
        try:
            # Try JSON parsing first
            parsed = json.loads(value)
            if not isinstance(parsed, list):
                raise ValueError("Parsed JSON is not a list.")
            config["org_account_ids"] = parsed
        except json.JSONDecodeError:
            # Fallback: treat as comma-separated string
            config["org_account_ids"] = [v.strip() for v in value.split(",") if v.strip()]

def maybe_parse_ad_account_ids(config):
    """ad_account_ids (optional): the only ad accounts to sync, as a list, a JSON list or a
    comma-separated string. Missing or empty: every ad account of the organizations."""
    value = config.get("ad_account_ids")
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = [v.strip() for v in value.split(",") if v.strip()]
        value = parsed
    if value is None:
        value = []
    if not isinstance(value, list):
        raise ValueError("ad_account_ids must be a list or a comma-separated string")
    config["ad_account_ids"] = [str(v).strip() for v in value if str(v).strip()]

@singer.utils.handle_top_exception(LOGGER)
def main():

    parsed_args = singer.utils.parse_args(REQUIRED_CONFIG_KEYS)
    maybe_parse_org_account_ids(parsed_args.config)
    maybe_parse_ad_account_ids(parsed_args.config)
    with SnapchatClient(parsed_args.config['client_id'],
                        parsed_args.config['client_secret'],
                        parsed_args.config['refresh_token'],
                        parsed_args.config.get('request_timeout'),
                        parsed_args.config['user_agent']) as client:

        state = {}
        if parsed_args.state:
            state = parsed_args.state

        config = {}
        if parsed_args.config:
            config = parsed_args.config

        if parsed_args.discover:
            do_discover()
        elif parsed_args.catalog:
            _sync(client=client,
                 config=config,
                 catalog=parsed_args.catalog,
                 state=state)

if __name__ == '__main__':
    main()
