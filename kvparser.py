#!/usr/bin/env python

import argparse
import json
import os.path
import re
import time
import sys
import logging

import requests


logging.basicConfig(format='%(asctime)s %(levelname)s: %(name)s - %(message)s', level=logging.INFO)
log = logging.getLogger('In kvparser module')

# Please do not touch this regexp.
token_re = re.compile(r'(?P<token>\$\{(?P<token_name>([a-zA-Z_]*))\})')
retries = 10


# Method reads property file, ignores comments & builds parsed json
def parse_file(prof_file, env_data, overrides, properties_json):
    if os.path.isfile(prof_file):
        with open(prof_file, 'r', encoding='utf8') as f:
            for property_line in f.readlines():
                try:
                    property_line = property_line.strip('\n').strip()
                    if not property_line or property_line.startswith('#'):
                        continue
                    key, value = property_line.split('=', maxsplit=1)
                    log.info("Processing key: `%s`",  key)
                    if key in properties_json:
                        log.info("skipping duplicate key %s", key)
                    else:
                        if key in overrides:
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
                    log.info("Property Line '%s' could not be parsed: %s", (property_line, str(ex)))
                    continue
    else:
        log.info("Template '%s' does not exist", prof_file)
    return properties_json


def main():
    # defining script arguments
    parser = argparse.ArgumentParser()
    parser.add_argument('--workDir', default='config',
                        help='absolute or relative path to directory with unpacked config.tar templates for target configuration version')
    parser.add_argument('--endpointsFile', required=True,
                        help='absolute or relative path to file with target endpoints to put to template before pushing to consul')
    parser.add_argument('--precedence', required=True, nargs='+', default='[]',
                        help='precedence in which property value need to be considered. example : ks int mcom ')
    parser.add_argument('--proploc', required=True,
                        help='processed property file location ')
    parser.add_argument('--overrides', default='{}')
    # parsing arguments and defaults
    args = parser.parse_args()

    prop_precedence = args.precedence
    prop_precedence.append('default')
    log.info("properties will be processed in %s precedence", str(prop_precedence))

    # Reading Env Info & Env Interfaces - Have to be parameterised into Jenkins & will change at run time for each env
    with open(args.endpointsFile,'r') as envRead:
        envData = json.loads(envRead.read())
    brand = envData['brand']
    siteRelease = envData['siteRelease']

    overrides = json.loads(args.overrides)
    props = {}
    for seq in prop_precedence:
        if seq == 'default':
            key = 'application.properties'
        else:
            key = "application-%s.properties" %seq
        propFile = os.path.join(os.path.dirname(args.workDir), key)
        if os.path.exists(propFile):
            props = parse_file(propFile, envData, overrides, props)
        else:
            log.info ("File %s missing. skipping it", propFile)
    property_file = open(os.path.join(os.path.dirname(args.proploc),"application.properties"), "w+")
    with open(os.path.join(os.path.dirname(args.proploc),"application.properties"), "w+") as property_file:
        for key,value in props.items():
            property_file.write("%s=%s\n" % (key,value))


if __name__ == '__main__':
    main()
