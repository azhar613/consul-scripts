# /usr/bin/python

import argparse
import json
import os
import time

import requests
from requests.auth import HTTPBasicAuth

retries = 10

# Loads data into Consul one key at a time using Http api
def load_to_consul(_consul, _props, _contextPath, _token, _pass):
    session = requests.Session()
    for key, value in _props.items():
        attempt = 0
        url = _consul + _contextPath + '/' + key
        headers = {'X-Consul-Token': _token}
        r = session.get(url +'?raw', headers=headers, timeout=30)
        if _pass:
            auth = HTTPBasicAuth('consul-ui', _pass)
            session.auth = auth
        if r.status_code == 200:
            if r.content.decode('utf-8') == value.replace('"', '\"'):
                print("Consul - {consul} Context - {context} Key - {key}  currentValue - {cur_value} suppliedValue - {sup_value} Message - Current value matches supplied skipping".format(key=key,consul=_consul.replace('/v1/kv',''),context=_contextPath,cur_value=r.content.decode('utf-8'),sup_value=value.replace('"', '\"')))
            elif value.replace('"', '\"').lower() not in ("true", "false"):
                print("Consul - {consul} Context - {context} Key - {key}  currentValue - {cur_value} suppliedValue - {sup_value} Message - Only boolean strings supported".format(key=key,consul=_consul.replace('/v1/kv',''),context=_contextPath,cur_value=r.content.decode('utf-8'),sup_value=value.replace('"', '\"')))
            else:
                print("Consul - {consul} Context - {context} Key - {key}  currentValue - {cur_value} suppliedValue - {sup_value} Message - Updating to value supplied".format(key=key,consul=_consul.replace('/v1/kv',''),context=_contextPath,cur_value=r.content.decode('utf-8'),sup_value=value.replace('"', '\"')))
                while True:
                    try:
                        r = session.put(url, data=value.replace('"', '\"'), headers=headers, timeout=30)
                        r.raise_for_status()
                        break
                    except Exception as ex:
                        print("Loading `%s` failed. Error: `%s` Attempt `%s`. Retrying after 1 sec." % (
                        key, str(ex), str(attempt)))
                        if attempt > retries:
                            raise
                        session.close()
                        time.sleep(1)
                        session = requests.Session()
                        if _pass:
                            auth = HTTPBasicAuth('consul-ui', _pass)
                            session.auth = auth
                        attempt += 1
        elif r.status_code == 404:
            print("Consul - {consul} Context - {context} Key - {key}  currentValue - {cur_value} suppliedValue - {sup_value} Message - Can not add non existing key".format(key=key,consul=_consul.replace('/v1/kv',''),context=_contextPath,cur_value=r.content.decode('utf-8'),sup_value=value.replace('"', '\"')))
        else:
            print("Consul - {consul} Context - {context} Key - {key}  currentValue - {cur_value} suppliedValue - {sup_value} Message - Unable to verify key".format(key=key,consul=_consul.replace('/v1/kv',''),context=_contextPath,cur_value=r.content.decode('utf-8'),sup_value=value.replace('"', '\"')))
    session.close()


def main():

    # defining script arguments
    parser = argparse.ArgumentParser()
    parser.add_argument('--consulEndpoint', default='https://consul-prod-central.devops.fds.com',
                        help='target consul cluster endpoint')
    parser.add_argument('--consulSecret', default='',
                        help='secret for consul rest api for case when we have security enabled; Empty by default and considered as not secured')
    parser.add_argument('--consulRootContext', default='prod/mcom-prod-central',
                        help='default root context to make updates to in Consul')
    parser.add_argument('--brand', default='mcom',
                        help='default root context to make updates to in Consul')
    parser.add_argument('--basicPass', default='')

    args = parser.parse_args()

    # reading json file names in directory to initialize app list
    appList = []

    for file in os.listdir('Overrides/' + args.brand):
        if "json" in file:
            appList.append(file.replace('.json', ''))

    for appName in appList:
        fileName = 'Overrides/' + args.brand + '/' + appName + '.json'
        overrideFile = open(fileName, 'r')
        fileContent = overrideFile.read()

        if fileContent:
            overrideJson = {}
            overrideJson = json.loads(fileContent)
            for appVers in overrideJson:
                if args.consulRootContext == 'int/staging':
                    ksProfile = appName + '-int'
                elif args.consulRootContext == 'dev/dev':
                      ksProfile = appName + '-dev'
                elif args.consulRootContext == 'qa/qa':
                      ksProfile = appName + '-qa'
                elif args.consulRootContext == 'perf/perf':
                      ksProfile = appName + '-perf'
                elif args.consulRootContext.startswith('prod'):
                      ksProfile = appName + '-prod'
                #ksProfile = appName + '-int' # This automation only supports updates to KillSwitch profile
                profileProps = overrideJson[appVers]
                baseKvPath = args.consulRootContext + '/' + appName + '/' + appVers + '/' + ksProfile
                load_to_consul(args.consulEndpoint + '/v1/kv/', profileProps, baseKvPath, args.consulSecret, args.basicPass)
        else:
            print("File {fileName} exists but no content skipping".format(fileName=fileName))

if __name__ == '__main__':
    main()
