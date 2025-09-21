#/usr/bin/python
import os, sys, requests, base64, json, tarfile

#Replaces env interface values
def replaceInterfaces(_value,_envData):
    for key, value in _envData.items():
        if key in _value:
            _value=_value.replace("${"+key+"}",value)
    return _value

# Method reads property file, ignores comments & builds parsed json
def parseFiles(_propFile, _envData):
  properties_json={}
  propRead=open(_propFile,"r")
  for property_line in propRead.read().split('\n'):
    if property_line.startswith("#") or property_line.isspace() or not property_line:
      continue
    key, value =property_line.split('=')[:2]
    properties_json.update({key:value})
    if "${" in value and "}" in value:
      value=replaceInterfaces(value,_envData)
      properties_json.update({key:value})
  return properties_json

#Loads data into Consul one key at a time using Http api
def loadConsulApi(_props,_contextPath):
  for key,value in _props.items():
    url='https://'+consulHost+"/v1/kv/"+_contextPath+"/"+key+"?token="+envToken
    res=requests.put(url, data=value, verify=False)

#Initializing Variables - Have to be parameterised into Jenkins
envProfile=sys.argv[1]
envContext=sys.argv[2]
appName=sys.argv[3]
configVersion=sys.argv[4]

#Reading Consul Data for Profile - Have to be parameterised into Jenkins / put into Secrets in Jenkins
consulFile="inputs/"+envProfile+".json"
print(consulFile)
consulRead=open(consulFile,"r")
consulData=json.loads(consulRead.read())
consulHost=consulData['consul_host']
orchToken=consulData['consul_orch_token']

#Reading Env Info & Env Interfaces - Have to be parameterised into Jenkins & will change at run time for each env
envFile="inputs/"+envContext+".json"
envRead=open(envFile,"r")
envData=json.loads(envRead.read())
brand=envData['brand']
siteRelease=envData['siteRelease']

#Reading SiteRelease Interfaces & Adding to Env Info - Have to be parameterised into Jenkins & will change for each env
intFile="inputs/"+siteRelease+"-interfaces.json"
intRead=open(intFile,"r")
intData=json.loads(intRead.read())
envData.update(intData)

#Get Consul Token Secret for Env Using Accessor ID
tokenFile="inputs/"+envProfile+"-"+envContext+".json"
tokenRead=open(tokenFile,"r")
tokenData=json.loads(tokenRead.read())
tokenAccessId=tokenData['AccessorId']
url='https://'+consulHost+'/v1/acl/token/'+tokenAccessId+'?token='+orchToken
res=requests.get(url, verify=False)
if res.status_code == 200:
  resp=[]
  resp=json.loads(res.content.decode("utf-8"))
  envToken=resp['SecretID']
else:
  envToken=""

#Extracting tar file into working directory
os.system('rm -rf working_dir')
os.system('mkdir working_dir')
tarFile="inputs/"+appName+"-"+configVersion+".tar.gz"
tar=tarfile.open(tarFile)
tar.extractall(path='working_dir')

#Loading KV to Consul (KS + Profile + Brand + Defaults)
processFile={'application-ks.properties': envProfile+"/"+envContext+"/"+appName+"/"+configVersion+"/"+appName+"/ks",'application-'+envProfile+'.properties': envProfile+"/"+envContext+"/"+appName+"/"+configVersion+"/"+appName+"/"+envProfile,'application-'+brand+'.properties': envProfile+"/"+envContext+"/"+appName+"/"+configVersion+"/"+appName+"/"+brand,'application.properties': envProfile+"/"+envContext+"/"+appName+"/"+configVersion+"/"+appName}
for key, value in processFile.items():
    propFile="working_dir/"+appName+"-"+configVersion+"/config/"+key
    props=parseFiles(propFile, envData)
    loadConsulApi(props,value)
