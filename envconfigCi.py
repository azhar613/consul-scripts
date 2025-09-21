#!/usr/bin/env python

import argparse
import json
import os

import yaml


# Replaces env interface values
def replaceInterfaces(_value, _envData):
    for key, value in _envData.items():
        if key in _value:
            _value = _value.replace('${' + key + '}', str(value))
    return _value


# Method reads property file, ignores comments & builds parsed json
def parseFiles(_propFile, _envData):
    properties_json = {}
    try:
        propRead = open(_propFile, 'r')
        for property_line in propRead.read().split('\n'):
            if property_line.startswith('#') or property_line.isspace() or not property_line:
                continue
            key = property_line.split('=')[:1][0]
            value_parts = property_line.split('=')[1:]
            value = '='.join(value_parts)
            properties_json.update({key: value})
            if '${' in value and '}' in value:
                value = replaceInterfaces(value, _envData)
                properties_json.update({key: value})
        propRead.close()
    except Exception as ex:
        print("template %s does not exist: %s" % (_propFile, str(ex)))
        properties_json = {}
        pass
    return properties_json


# Function for merging two dicts, added as function for better control on priority handling for profiles
def mergeDicts(_dict1, _dict2):
    for key, value in _dict2.items():
        _dict1[key] = value
    return _dict1


def create_props_yaml(envConfig):
    with open('polaris-props.yaml', 'w') as f:
        props = "mapData: |-\n"
        for k, v in envConfig.items():
            props = props + '  ' + k + '=' + v + '\n'
        f.write(props)


def main():
    # defining script arguments
    parser = argparse.ArgumentParser()
    parser.add_argument('--envType', default='int',
                        help='Envitonment type, can be int or prod; int by default')
    parser.add_argument('--workDir', default='envconfigs',
                        help='absolute or relative path to directory with unpacked config.tar templates for target configuration version')
    parser.add_argument('--endpointsFile', required=True,
                        help='absolute or relative path to file with target endpoints to put to template before pushing to consul')
    # parsing arguments and defaults
    args = parser.parse_args()

    env_type = args.envType
    work_dir = args.workDir
    endpoints_file = args.endpointsFile

    # Reading Env Info & Env Interfaces - Have to be parameterised into Jenkins & will change at run time for each env
    envRead = open(endpoints_file, 'r')
    envData = json.loads(envRead.read())
    envRead.close()
    brand = envData['brand']
    siteRelease = envData['siteRelease']

    # Reading SiteRelease Interfaces & Adding to Env Info - Have to be parameterised into Jenkins & will change for each env
    intFile = 'inputs/' + siteRelease + '-interfaces.json'
    if os.path.isfile(intFile):
        intRead = open(intFile, 'r')
        intData = json.loads(intRead.read())
        intRead.close()
        envData.update(intData)

    # Loading Env files with replacing, combining profiles and saving to file
    processFile = ['gcp/common/.env',
                   'gcp/' + brand + '/.env',
                   'gcp/' + env_type + '/.env']
    envConfig = {}
    for template in processFile:
        propFile = work_dir + '/' + template
        props = parseFiles(propFile, envData)
        print("======profile %s ========" % propFile)
        print(props)
        envConfig = mergeDicts(envConfig, props)
    print(envConfig)
    print(yaml.safe_dump({'mapData': envConfig}, default_flow_style=False))

    create_props_yaml(envConfig)
    # with open('polaris-props.yaml', 'w') as outfile:
    #   yaml.safe_dump({'mapData': envConfig}, outfile, default_flow_style=False)
    # get_props_yaml(envConfig)


if __name__ == '__main__':
    main()
