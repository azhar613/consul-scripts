import json
import argparse
import os
import yaml

def properties(overrides='{}', overrides_file='', props_file='.env', new_props_file='new.env'):
    overrides = json.loads(overrides)

    if not overrides_file == '' or os.path.isfile(overrides_file):
        with open(overrides_file) as f:
            overrides_from_file = json.load(f)
    else:
        overrides_from_file = json.loads('{}')

    with open(props_file) as f:
        all_props = f.readlines()

    new_props = dict()
    for prop in all_props:
        if prop.strip() == None or prop.strip() == "" or prop.strip().startswith("#"):
            continue
        key, value = prop.strip().split('=', 1)

        if key in overrides.keys():
            new_props[key] = overrides[key]
        elif key in overrides_from_file.keys():
            new_props[key] = overrides_from_file[key]
        else:
            new_props[key] = value

    with open(new_props_file, "w") as f:
        yaml.dump({"mapData": new_props}, f, default_flow_style=False, indent=2)

def arguments():
    parser = argparse.ArgumentParser(description='cmp-app properties resolver')

    parser.add_argument('--overrides', dest='overrides', default='{}', type=str,
                        help='overrides in json format')
    parser.add_argument('--overrides-file', dest='overrides_file', default='', type=str, help='overrides file')
    parser.add_argument('--props-file', dest='props_file', type=str, help='properties file location such as location to .env file')
    parser.add_argument('--new-props-file', dest='new_props_file', type=str, default='new_props_cm.yaml', help='new property file cm yaml to write to')
    args = parser.parse_args()

    properties(overrides=args.overrides, overrides_file=args.overrides_file, props_file=args.props_file, new_props_file=args.new_props_file)

if __name__ == "__main__":
    arguments()
