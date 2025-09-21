#!/usr/bin/env python

import argparse
import yaml
import json
import os.path
import re
import time
import sys

import requests
from requests.auth import HTTPBasicAuth

# Please do not touch this regexp.
token_re = re.compile(r'(?P<token>\$\{(?P<token_name>([a-zA-Z0-9_]*))\})')
retries = 10


class configManagerOptions(object):

    def __init__(self):
        parser = argparse.ArgumentParser(
            usage='''configManager.py <command> [<args>]

command options:
   consulLoad     Parse properties & load to consul for JavaApps
   javaTextFile   Parse properties & return text file for JavaApps
   nodeTextFile   Parse properties & return text file for NodeApps
''')
        parser.add_argument('command', help='consulLoad (or) javaTextFile (or) nodeTextFile')
        args = parser.parse_args(sys.argv[1:2])
        if not hasattr(self, args.command):
            print('Unrecognized command')
            parser.print_help()
            exit(1)
        # use dispatch pattern to invoke method with same name
        getattr(self, args.command)()

    # Method reads property file, ignores comments & builds parsed json
    def parse_file(self, prof_file, env_data, overrides, interfaces, secrets):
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
                                if token_name in interfaces:
                                    value = value.replace(token, interfaces[token_name])
                                if token_name in secrets:
                                    value = value.replace(token, secrets[token_name])
                            properties_json[key] = value
                    except Exception as ex:
                        print("Property Line '%s' could not be parsed: %s" % (property_line, str(ex)))
                        continue
        else:
            print("Template '%s' does not exist" % prof_file)
        return properties_json

    # Loads data into Consul one key at a time using Http api
    def load_to_consul(self, _consul, _props, _contextPath, _token, _pass):
        session = requests.Session()
        if _pass:
            auth = HTTPBasicAuth('consul-ui', _pass)
            session.auth = auth
        for key, value in _props.items():
            attempt = 0
            url = _consul + _contextPath + '/' + key
            headers = {'X-Consul-Token': _token}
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
                    if _pass:
                        auth = HTTPBasicAuth('consul-ui', _pass)
                        session.auth = auth
                    attempt += 1
        session.close()

    def create_props_yaml(self, envConfig, formatting='multiline'):
        with open('props.yaml', 'w') as f:
            if formatting == 'multiline':
                _final_props = "mapData: |-\n"
                for k, v in envConfig.items():
                    _final_props = _final_props + "  {}={}\n".format(k, v)  # pay attention to the two space symbols
                f.write(_final_props)
            elif formatting == 'key-value':
                yaml.dump({"mapData": envConfig}, f, default_flow_style=False, indent=2)
            else:
                raise ValueError(f"format `{formatting}` is not valid. Avaliable: multiline, key-value")

    def consulLoad(self):
        parser = argparse.ArgumentParser(
            description='consulLoad args parse')
        parser.add_argument('--appName', required=True,
                            help='spring application name for bootstrap context, eg: homepage-xapi')
        parser.add_argument('--workDir', default='config',
                            help='absolute or relative path to directory with unpacked config.tar templates for target configuration version')
        parser.add_argument('--configVersion', required=True,
                            help='version of config.tar with consigutation templates we going to process')
        parser.add_argument('--brand', required=True,
                            help='Brand MCOM/BCOM for which this is being processed')
        parser.add_argument('--siteRelease', required=True,
                            help='Site release eg: 19.03 this is being processed for, required to replace interfaces placeholders')
        parser.add_argument('--envName', required=True,
                            help='Environment name in zeus to map configuration to - for example mcom-071')
        parser.add_argument('--envType', default='int',
                            help='Environment type, can be int or prod; int by default')
        parser.add_argument('--consulEndpoint', default='https://consul-integration.devops.fds.com',
                            help='target consul cluster endpoint')
        parser.add_argument('--consulSecret', default='',
                            help='secret for consul rest api for case when we have security enabled; Empty by default and considered as not secured')
        parser.add_argument('--profiles', default='',
                            help='List of scopes to process eg: mcom,int,ks')
        parser.add_argument('--contractsFile', default='')
        parser.add_argument('--contracts', default='{}')
        parser.add_argument('--overridesFile', default='')
        parser.add_argument('--overrides', default='{}')
        parser.add_argument('--basicPass', default='')

        # parsing arguments and defaults
        args = parser.parse_args(sys.argv[2:])
        print('Running consulLoad Option')

        app_name = args.appName
        work_dir = args.workDir
        config_version = args.configVersion

        brand = args.brand
        siteRelease = args.siteRelease

        env_name = args.envName
        env_type = args.envType

        consul_endpoint = args.consulEndpoint
        consul_secret = args.consulSecret

        contractsFile = args.contractsFile
        overridesFile = args.overridesFile

        basicPass = args.basicPass

        if contractsFile:
            with open(contractsFile) as f:
                contracts = json.loads(f.read())
        else:
            contracts = json.loads(args.contracts)

        if overridesFile:
            with open(overridesFile) as f:
                overrides = json.loads(f.read())
        else:
            overrides = json.loads(args.overrides)

        secrets_file = 'secrets'
        interfaces_file = 'interfaces'

        with open(secrets_file) as f:
            secrets_raw = yaml.safe_load(f)

        with open(interfaces_file) as f:
            interfaces_raw = yaml.safe_load(f)

        fetch_key = brand.upper() + '_' + env_type.upper()

        secrets_parsed = {}
        interfaces_parsed = {}

        for sec in secrets_raw.items():
            if fetch_key in sec[1]:
                secrets_parsed.update({sec[0]: sec[1][fetch_key]})

        for intf in interfaces_raw.items():
            if fetch_key in intf[1]:
                interfaces_parsed.update({intf[0]: intf[1][fetch_key]})

        _profiles = [x.strip() for x in args.profiles.split(',')]

        baseKvPath = env_type + '/' + env_name + '/' + app_name + '/' + config_version + '/' + app_name

        processFiles = {}
        processFiles.update({'application.properties': baseKvPath})

        if brand == 'bcom':
            prop = work_dir + 'application-ks-bcom.properties'
            validate = os.path.isfile(prop)
            if validate:
                processFiles.update({'application' + '-' + 'ks-bcom' + ".properties": baseKvPath + '-' + 'ks'})
                _profiles.remove('ks')

        for profile in _profiles:
            if profile != '':
                processFiles.update({'application' + '-' + profile + ".properties": baseKvPath + '-' + profile})

        for key, value in processFiles.items():
            propFile = work_dir + '/' + key
            print('Process `%s` file' % propFile)
            props = self.parse_file(propFile, contracts, overrides, interfaces_parsed, secrets_parsed)
            self.load_to_consul(consul_endpoint + '/v1/kv/', props, value, consul_secret, basicPass)

    def javaTextFile(self):
        parser = argparse.ArgumentParser(
            description='javaTextFile args parse')
        parser.add_argument('--appName', required=True,
                            help='spring application name for bootstrap context, eg: homepage-xapi')
        parser.add_argument('--workDir', default='config',
                            help='absolute or relative path to directory with unpacked config.tar templates for target configuration version')
        parser.add_argument('--configVersion', required=True,
                            help='version of config.tar with consigutation templates we going to process')
        parser.add_argument('--brand', required=True,
                            help='Brand MCOM/BCOM for which this is being processed')
        parser.add_argument('--siteRelease',
                            help='Site release eg: 19.03 this is being processed for, required to replace interfaces placeholders')
        parser.add_argument('--envType', default='int',
                            help='Environment type, can be int or prod; int by default')
        parser.add_argument('--profiles', default='',
                            help='List of scopes to process eg: mcom,int,ks')
        parser.add_argument('--contractsFile', default='')
        parser.add_argument('--contracts', default='{}')
        parser.add_argument('--overridesFile', default='')
        parser.add_argument('--overrides', default='{}')
        parser.add_argument('--formatting', default='multiline', choices=['multiline', 'key-value'],
                            help='Specify format of output config: multiline or key-value')

        # parsing arguments and defaults
        args = parser.parse_args(sys.argv[2:])
        print('Running javaTextFile Option')

        app_name = args.appName
        work_dir = args.workDir
        config_version = args.configVersion

        brand = args.brand
        siteRelease = args.siteRelease

        env_type = args.envType

        contractsFile = args.contractsFile
        overridesFile = args.overridesFile

        if contractsFile:
            with open(contractsFile) as f:
                contracts = json.loads(f.read())
        else:
            contracts = json.loads(args.contracts)

        if overridesFile:
            with open(overridesFile) as f:
                overrides = json.loads(f.read())
        else:
            overrides = json.loads(args.overrides)

        secrets_file = 'secrets'
        interfaces_file = 'interfaces'

        with open(secrets_file) as f:
            secrets_raw = yaml.safe_load(f)

        with open(interfaces_file) as f:
            interfaces_raw = yaml.safe_load(f)

        fetch_key = brand.upper() + '_' + env_type.upper()

        secrets_parsed = {}
        interfaces_parsed = {}

        for sec in secrets_raw.items():
            if fetch_key in sec[1]:
                secrets_parsed.update({sec[0]: sec[1][fetch_key]})

        for intf in interfaces_raw.items():
            if fetch_key in intf[1]:
                interfaces_parsed.update({intf[0]: intf[1][fetch_key]})

        _profiles = [x.strip() for x in args.profiles.split(',')]

        processFiles = []
        processFiles.append('application.properties')
        for profile in _profiles:
            if profile != '':
                processFiles.append('application' + '-' + profile + ".properties")

        envConfig = {}

        for template in processFiles:
            propFile = work_dir + '/' + template
            print("===Processing===Profile %s =====" % propFile)
            props = self.parse_file(propFile, contracts, overrides, interfaces_parsed, secrets_parsed)
            for key, value in props.items():
                envConfig[key] = value
        self.create_props_yaml(envConfig, formatting=args.formatting)

    def nodeTextFile(self):
        parser = argparse.ArgumentParser(
            description='nodeTextFile args parse')
        parser.add_argument('--envType', default='int',
                            help='Environment type, can be int or prod; int by default')
        parser.add_argument('--workDir', default='envconfigs',
                            help='absolute or relative path to directory with unpacked config.tar templates for target configuration version')
        parser.add_argument('--brand', required=True,
                            help='Brand MCOM/BCOM for which this is being processed')
        parser.add_argument('--siteRelease', required=True,
                            help='Site release eg: 19.03 this is being processed for, required to replace interfaces placeholders')
        parser.add_argument('--contractsFile', default='')
        parser.add_argument('--contracts', default='{}')
        parser.add_argument('--overridesFile', default='')
        parser.add_argument('--overrides', default='{}')
        parser.add_argument('--configLocation', default='')
        parser.add_argument('--formatting', default='multiline', choices=['multiline', 'key-value'],
                            help='Specify format of output config: multiline or key-value')

        # parsing arguments and defaults
        args = parser.parse_args(sys.argv[2:])
        print('Running nodeTextFile Option')

        env_type = args.envType
        work_dir = args.workDir
        brand = args.brand
        if args.configLocation:
            processFiles = [args.configLocation]
        else:
            processFiles = [work_dir + '/gcp/common/.env',
                            work_dir + '/gcp/' + brand + '/.env',
                            work_dir + '/gcp/' + env_type + '/.env']

        contractsFile = args.contractsFile
        overridesFile = args.overridesFile

        if contractsFile:
            with open(contractsFile) as f:
                contracts = json.loads(f.read())
        else:
            contracts = json.loads(args.contracts)

        if overridesFile:
            with open(overridesFile) as f:
                overrides = json.loads(f.read())
        else:
            overrides = json.loads(args.overrides)

        secrets_file = 'secrets'
        interfaces_file = 'interfaces'

        with open(secrets_file) as f:
            secrets_raw = yaml.safe_load(f)

        with open(interfaces_file) as f:
            interfaces_raw = yaml.safe_load(f)

        fetch_key = brand.upper() + '_' + env_type.upper()

        secrets_parsed = {}
        interfaces_parsed = {}

        for sec in secrets_raw.items():
            if fetch_key in sec[1]:
                secrets_parsed.update({sec[0]: sec[1][fetch_key]})

        for intf in interfaces_raw.items():
            if fetch_key in intf[1]:
                interfaces_parsed.update({intf[0]: intf[1][fetch_key]})

        envConfig = {}

        for file in processFiles:
            propFile = file
            print("===Processing===Profile %s =====" % propFile)
            props = self.parse_file(propFile, contracts, overrides, interfaces_parsed, secrets_parsed)
            for key, value in props.items():
                envConfig[key] = value
        if not envConfig:
            propFile = work_dir + '/' + brand + '/' + '.env'
            print("Fallback to default config file: %s", propFile)
            props = self.parse_file(propFile, contracts, overrides, interfaces_parsed, secrets_parsed)
            for key, value in props.items():
                envConfig[key] = value
        if not envConfig:
            print("Configuration is empty")
            exit(1)
        self.create_props_yaml(envConfig, formatting=args.formatting)


if __name__ == '__main__':
    configManagerOptions()
