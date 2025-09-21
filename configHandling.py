#!/usr/bin/env python

import argparse
import yaml
import json
import re
import time
import os

import requests
from requests.auth import HTTPBasicAuth
requests.packages.urllib3.disable_warnings()

# Please do not touch this regexp.
token_re = re.compile(r'(?P<token>\$\{(?P<token_name>([a-zA-Z0-9_]*))\})')
retries = 10

class configClass(object):

    def __init__(self, target_fmt='multiline', secrets={}, interfaces={}, contracts={}, overrides={}, profiles=[]):
        self.targetFormat = target_fmt
        self.secretsData = secrets
        self.interfacesData = interfaces
        self.contractsData = contracts
        self.overridesData = overrides
        self.profilesData = profiles

    @staticmethod
    def process_file(profile, environment, overrides, interfaces, secrets):
        properties_json = {}
        if os.path.isfile(profile):
            with open(profile, 'r', encoding='utf8') as f:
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
                            for match in token_re.finditer(value):
                                token_name = match.group('token_name')
                                token = match.group('token')
                                if token_name in environment:
                                    value = value.replace(token, environment[token_name])
                                if token_name in interfaces:
                                    value = value.replace(token, interfaces[token_name])
                                if token_name in secrets:
                                    value = value.replace(token, secrets[token_name])
                            properties_json[key] = value
                    except Exception as ex:
                        print("Property Line '%s' could not be parsed: %s" % (property_line, str(ex)))
                        continue
        else:
            print("Template '%s' does not exist" % profile)
        return properties_json

    @staticmethod
    def push_to_consul(props, contextPath, token, passwd, user='consul-ui',
                       consul='https://consul-integration.devops.fds.com'):
        session = requests.Session()
        if passwd:
            auth = HTTPBasicAuth(user, passwd)
            session.auth = auth
        for key, value in props.items():
            attempt = 0
            url = consul+'/v1/kv/'+contextPath+'/'+key
            if token:
                headers = {'X-Consul-Token': token}
            print("Loading `%s`" % key)
            while True:
                try:
                    r = session.put(url, data=value.replace('"', '\"'), headers=headers, timeout=30, verify=False)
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
                    if passwd:
                        auth = HTTPBasicAuth(user, passwd)
                        session.auth = auth
                    attempt += 1
        session.close()

    @staticmethod
    def create_props_yaml(envConfig, formatting='multiline'):
        with open('props.yaml', 'w') as f:
            if formatting == 'multiline':
                _final_props = "mapData: |-\n"
                for k, v in envConfig.items():
                    _final_props = _final_props+"  {}={}\n".format(k, v)  # pay attention to the two space symbols
                f.write(_final_props)
            elif formatting == 'key-value':
                yaml.dump({"mapData": envConfig}, f, default_flow_style=False, indent=2)
            else:
                raise ValueError('format is not valid. Avaliable: multiline, key-value, consul')

    @staticmethod
    def consulCfg():
        # relying on environment variables to set consul endpoint cponfiguration
        return os.getenv('CONSUL_USER', ''), os.getenv('CONSUL_PASSWORD', ''), os.getenv('CONSUL_TOKEN', ''), os.getenv('CONSUL_ENDPOINT', '')
            
    def processConfiguration(self):
        if self.targetFormat == 'consul':
            consulUser,consulPwd,consulToken,consulEndpoint = configClass.consulCfg()
            for profile in self.profilesData:
                if os.path.isfile(profile['location']):
                    configClass.push_to_consul(configClass.process_file(profile['location'], self.contractsData,
                                                                        self.overridesData, self.interfacesData,
                                                                        self.secretsData),
                                               profile['context'], consulToken, consulPwd, consulUser, consulEndpoint)
                else:
                    print("Profile template file not found within defined location - `%s`" % profile['location'])
                    exit(1)
        else:
            config = {}
            for profile in self.profilesData:
                props = configClass.process_file(profile['location'], self.contractsData, self.overridesData,
                                                 self.interfacesData, self.secretsData)
                for key, value in props.items():
                    config[key] = value
            if not config:
                print("Configuration is empty")
                exit(1)
            configClass.create_props_yaml(config, formatting=self.targetFormat)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='config handling script arguments')
    parser.add_argument('--appName', default='',
                        help='spring application name for bootstrap context, eg: homepage-xapi - '\
                             'required for consul target to build context path')
    parser.add_argument('--workDir', default='config',
                        help='absolute or relative path to directory with unpacked config.tar templates'\
                             ' for target configuration version')
    parser.add_argument('--formatting', default='multiline', choices=['multiline', 'key-value', 'consul'],
                        help='Specify formatTarget of resulting config: consul, multiline or key-value.'\
                             ' In case consul is a target you will need to define environment variables CONSUL_ENDPOINT'\
                             ' and CONSUL_TOKEN (or CONSUL_USER + CONSUL_PASSWORD)' )
    parser.add_argument('--configVersion', default='',
                        help='version of config.tar with consigutation templates we going to process - required for '\
                             'consul target to build context path')
    parser.add_argument('--brand', default='MCOM',
                        help='Brand MCOM/BCOM for which this is being processed')
    parser.add_argument('--siteRelease', default='master',
                        help='Site release eg: 19.03 this is being processed for - source for '\
                             'per-release interfaces placeholders')
    parser.add_argument('--envName', default='',
                        help='Environment name to map configuration to - for example mcom-071 or perf or prod - '\
                             'required for consul target to build context path')
    parser.add_argument('--envType', default='int',
                        help='Environment type, can be int or prod; int by default')
    parser.add_argument('--profiles', default='',
                        help='List of scopes to process eg: mcom,int,ks')
    parser.add_argument('--configLocation', default='',
                        help='Alternative profile template paths to include')
    parser.add_argument('--contractsFile', default='')
    parser.add_argument('--contracts', default='{}')
    parser.add_argument('--overridesFile', default='')
    parser.add_argument('--overrides', default='{}')
    
    # parsing arguments and defaults
    args = parser.parse_args()
    
    app_name = args.appName
    work_dir = args.workDir
    config_version = args.configVersion
    
    brand = args.brand
    siteRelease = args.siteRelease
    
    env_name = args.envName
    env_type = args.envType

    contractsFile = args.contractsFile
    overridesFile = args.overridesFile

    contracts = json.loads(args.contracts)
    if contractsFile:
        with open(contractsFile) as f:
            contracts.update(json.loads(f.read()))

    contracts['APP_RELEASE'] = siteRelease

    contracts['FULL_BRAND'] = 'bloomingdales' if brand == 'bcom' else 'macys'

    overrides = json.loads(args.overrides)
    if overridesFile:
        with open(overridesFile) as f:
            overrides.update(json.loads(f.read()))

    secrets_file = 'secrets'
    interfaces_file = 'interfaces'

    secrets_parsed = {}
    interfaces_parsed = {}

    fetch_key = brand.upper() + '_' + env_type.upper()
    
    if os.path.isfile(secrets_file):
        with open(secrets_file) as f:
            secrets_raw = yaml.safe_load(f)
        for sec in secrets_raw.items():
            if fetch_key in sec[1]:
                secrets_parsed.update({sec[0]: sec[1][fetch_key]})
        
    if os.path.isfile(interfaces_file):
        with open(interfaces_file) as f:
            interfaces_raw = yaml.safe_load(f)
        for intf in interfaces_raw.items():
            if fetch_key in sec[1]:
                interfaces_parsed.update({intf[0]: intf[1][fetch_key]})
            
    fetch_key = brand.upper() + '_' + env_type.upper()

    profiles_parsed = [x.strip() for x in args.profiles.split(',')]

    baseKvPath = env_type+'/'+env_name+'/'+app_name+'/'+config_version+'/'+app_name
    processFiles = []
    
    if args.configLocation:
        processFiles.append({'location': args.configLocation, 'context': baseKvPath})
    else:
        if os.path.isdir(work_dir+'/gcp'):
            print('nodejs config profiles processing')
            processFiles.append({'location': work_dir+'/gcp/common/.env', 'context': baseKvPath})
            for profile in profiles_parsed:
                if profile != '':
                    processFiles.append({'location': work_dir+'/gcp/'+profile+'/.env',
                                         'context': baseKvPath+'-'+profile})
        else:
            processFiles.append({'location': work_dir+'/application.properties', 'context': baseKvPath})
            if brand == 'bcom':
                if os.path.isfile(work_dir+'/application-ks-bcom.properties'):
                    processFiles.append({'location': work_dir+'/application-ks-bcom.properties',
                                         'context': baseKvPath+'-ks'})
                    profiles_parsed.remove('ks')
            for profile in profiles_parsed:
                if profile != '':
                    processFiles.append({'location': work_dir+'/application-'+ profile+'.properties',
                                         'context': baseKvPath+'-'+profile})
    configObject = configClass(args.formatting, secrets_parsed, interfaces_parsed, contracts, overrides, processFiles)
    configObject.processConfiguration()
    
