# /usr/bin/python

import argparse
import json
import os
import time

import requests
from requests.auth import HTTPBasicAuth

retries = 10

# Loads data into Consul one key at a time using Http API
def load_to_consul(_consul, _props, _contextPath, _token, _pass, allow_any_value=False):
    session = requests.Session()
    if _pass:
        session.auth = HTTPBasicAuth('consul-ui', _pass)

    for key, value in _props.items():
        attempt = 0
        url = _consul + _contextPath + '/' + key
        headers = {'X-Consul-Token': _token}

        r = session.get(url + '?raw', headers=headers, timeout=30)

        # Normalize value
        supplied_value = value.replace('"', '\"')

        if r.status_code == 200:
            current_value = r.content.decode('utf-8')

            # Skip if already matches
            if current_value == supplied_value:
                print(f"Consul - {_consul.replace('/v1/kv','')} Context - {_contextPath} "
                      f"Key - {key} Current - {current_value} Supplied - {supplied_value} "
                      "Message - Current value matches supplied, skipping")
                continue

            # For KS, only allow boolean values
            if not allow_any_value and supplied_value.lower() not in ("true", "false"):
                print(f"Consul - {_consul.replace('/v1/kv','')} Context - {_contextPath} "
                      f"Key - {key} Current - {current_value} Supplied - {supplied_value} "
                      "Message - Only boolean strings supported (KS)")
                continue

            # Update value
            print(f"Consul - {_consul.replace('/v1/kv','')} Context - {_contextPath} "
                  f"Key - {key} Current - {current_value} Supplied - {supplied_value} "
                  "Message - Updating to value supplied")

            while True:
                try:
                    r = session.put(url, data=supplied_value, headers=headers, timeout=30)
                    r.raise_for_status()
                    break
                except Exception as ex:
                    print(f"Loading `{key}` failed. Error: `{str(ex)}` Attempt `{attempt}`. Retrying...")
                    if attempt > retries:
                        raise
                    time.sleep(1)
                    attempt += 1

        elif r.status_code == 404:
            # Key not found, create new one
            print(f"Consul - {_consul.replace('/v1/kv','')} Context - {_contextPath} "
                  f"Key - {key} Supplied - {supplied_value} "
                  "Message - Key not found, creating new key")

            session.put(url, data=supplied_value, headers=headers, timeout=30)

        else:
            print(f"Consul - {_consul.replace('/v1/kv','')} Context - {_contextPath} "
                  f"Key - {key} Supplied - {supplied_value} "
                  "Message - Unable to verify key (HTTP {r.status_code})")

    session.close()


def main():
    # Arguments
    parser = argparse.ArgumentParser()
    parser.add_argument('--consulEndpoint', default='https://consul-prod-central.devops.fds.com',
                        help='Target Consul cluster endpoint')
    parser.add_argument('--consulSecret', default='',
                        help='Secret for Consul REST API (if security enabled)')
    parser.add_argument('--consulRootContext', default='prod/mcom-prod-central',
                        help='Default root context in Consul')
    parser.add_argument('--brand', default='mcom',
                        help='Brand folder under Overrides')
    parser.add_argument('--basicPass', default='')

    args = parser.parse_args()

    # Read override JSON files
    override_dir = 'Overrides/' + args.brand
    for file in os.listdir(override_dir):
        if not file.endswith('.json'):
            continue

        appName = file.replace('.json', '')
        filePath = os.path.join(override_dir, file)

        with open(filePath, 'r') as f:
            fileContent = f.read()

        if not fileContent.strip():
            print(f"File {filePath} exists but empty, skipping")
            continue

        overrideJson = json.loads(fileContent)

        for appVers in overrideJson:
            profileProps = overrideJson[appVers]

            if file.endswith('-ks.json'):
                # KillSwitch overrides (boolean-only)
                profile = appName
                baseKvPath = f"{args.consulRootContext}/{profile}/{appVers}/{appName}"
                load_to_consul(args.consulEndpoint + '/v1/kv/', profileProps, baseKvPath,
                               args.consulSecret, args.basicPass, allow_any_value=False)

            elif file.endswith('-app.json'):
                # Application property overrides (any value allowed)
                profile = appName
                baseKvPath = f"{args.consulRootContext}/{profile}/{appVers}/{appName}-profile"
                load_to_consul(args.consulEndpoint + '/v1/kv/', profileProps, baseKvPath,
                               args.consulSecret, args.basicPass, allow_any_value=True)

            else:
                print(f"File {filePath} does not match expected naming (-ks.json or -app.json), skipping")


if __name__ == '__main__':
    main()
