#!/usr/bin/env python

import argparse
import json
import os.path
import re
import time

import requests

# Please do not touch this regexp.
token_re = re.compile(r'(?P<token>\$\{(?P<token_name>([a-zA-Z_]*))\})')
retries = 10


# Method reads property file, ignores comments & builds parsed json
def parse_file(prof_file, env_data, overrides):
    properties_json = {}
    if os.path.isfile(prof_file):
        with open(prof_file, 'r', encoding='utf8') as f:
            for property_line in f.readlines():
                try:
                    property_line = property_line.strip('\n')
                    if property_line.startswith('#') or property_line.isspace() or not property_line:
                        continue
                    key, value = property_line.split('=', maxsplit=1)
                    print("Processing key: `%s`" % key)
                    if key in overrides.keys():
                        properties_json[key] = overrides.get(key)
                    else:
                        match = token_re.match(value)
                        if match:
                            token_name = match.group('token_name')
                            token = match.group('token')
                            if token_name in env_data:
                                value = value.replace(token, env_data[token_name])
                        properties_json[key] = value
                except Exception as ex:
                    print("Property Line '%s' could not be parsed: %s" % (property_line, str(ex)))
                    continue
    else:
        print("Template '%s' does not exist" % prof_file)
    return properties_json


# Loads data into Consul one key at a time using Http api
def load_to_consul(_consul, _props, _contextPath, _token):
    session = requests.Session()
    for key, value in _props.items():
        attempt = 0
        url = _consul + _contextPath + '/' + key
        headers = {'X-Consul-Token': _token}
        print("Loading `%s`" % key)
        while True:
            try:
                r = session.put(url, data=value.replace('"', '\"'), headers=headers, timeout=30)
                r.raise_for_status()
                break
            except Exception as ex:
                print("Loading `%s` failed. Error: `%s` Attempt `%s`. Retrying after 1 sec." % (key, str(ex), str(attempt)))
                if attempt > retries:
                    raise
                session.close()
                time.sleep(1)
                session = requests.Session()
                attempt += 1
    session.close()


def main():
    # defining script arguments
    parser = argparse.ArgumentParser()
    parser.add_argument('--consulEndpoint', default='https://consul-integration.devops.fds.com',
                        help='target consul cluster endpoint')
    parser.add_argument('--consulSecret', default='',
                        help='secret for consul rest api for case when we have security enabled; Empty by default and considered as not secured')
    parser.add_argument('--appName', required=True,
                        help='application name in spring bootstrap context, for example homepage-xapi')
    parser.add_argument('--envName', required=True,
                        help='Environment name in zeus to map configuration to - for example mcom-071')
    parser.add_argument('--envType', default='int',
                        help='Envitonment type, can be int or prod; int by default')
    parser.add_argument('--configVersion', required=True,
                        help='version of config.tar with consigutation templates we going to process')
    parser.add_argument('--workDir', default='config',
                        help='absolute or relative path to directory with unpacked config.tar templates for target configuration version')
    parser.add_argument('--endpointsFile', required=True,
                        help='absolute or relative path to file with target endpoints to put to template before pushing to consul')
    parser.add_argument('--overrides', default='{}')
    parser.add_argument('--custom-profiles', default='')
    # parsing arguments and defaults
    args = parser.parse_args()

    consul_endpoint = args.consulEndpoint

    app_name = args.appName
    env_name = args.envName
    env_type = args.envType
    overrides = args.overrides
    config_version = args.configVersion
    work_dir = args.workDir
    endpoints_file = args.endpointsFile

    # Reading Env Info & Env Interfaces - Have to be parameterised into Jenkins & will change at run time for each env
    envRead = open(endpoints_file, 'r')
    envData = json.loads(envRead.read())
    brand = envData['brand']
    siteRelease = envData['siteRelease']

    # Reading SiteRelease Interfaces & Adding to Env Info - Have to be parameterised into Jenkins & will change for each env
    intFile = 'inputs/' + siteRelease + '-interfaces.json'
    if os.path.isfile(intFile):
        intRead = open(intFile, 'r')
        intData = json.loads(intRead.read())
        envData.update(intData)
    overrides = json.loads(overrides)
    # Loading KV to Consul (KS + Profile + Brand + Defaults)
    baseKvPath = env_type + '/' + env_name + '/' + app_name + '/' + config_version + '/' + app_name
    processFile = {'application-ks.properties': baseKvPath + '-ks',
                   'application-' + env_type + '.properties': baseKvPath + '-' + env_type,
                   'application-' + brand + '.properties': baseKvPath + '-' + brand,
                   'application.properties': baseKvPath}

    if brand == 'bcom':
        if os.path.isfile(os.path.join(work_dir, 'application-ks-bcom.properties')):
            processFile['application-ks-bcom.properties'] = processFile.pop('application-ks.properties')

    _profiles = [x.strip() for x in args.custom_profiles.split(',')]
    for profile in _profiles:
        if profile != '':
            processFile.update({'application-' + profile + ".properties": baseKvPath + '-' + profile})

    for key, value in processFile.items():
        propFile = work_dir + '/' + key
        print('Process `%s` file' % propFile)
        props = parse_file(propFile, envData, overrides)
        print('Process `%s` file: %s' % (propFile, props))
        load_to_consul(consul_endpoint + '/v1/kv/', props, value, args.consulSecret)


if __name__ == '__main__':
    main()
