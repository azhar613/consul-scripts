#/usr/bin/python
import os, sys, requests, base64, json

#Initializing Variables
envProfile=sys.argv[1]
envContext=sys.argv[2]

#Reading Consul Data for Profile
consulFile="inputs/"+envProfile+".json"
consulRead=open(consulFile,"r")
consulData=json.loads(consulRead.read())
consulHost=consulData['consul_host']
orchToken=consulData['consul_orch_token']

#Creating Namespace
os.system("kubectl create namespace "+envContext)
print("Env namespace setup in kubernetes")

#Creating KV Root for Env
_headers={"X-Consul-Token": orchToken}
url='https://'+consulHost+'/v1/kv/'+envProfile+'/'+envContext+"/"
res=requests.put(url, headers=_headers)
if res.status_code == 200 and res.content.decode("utf-8") == "true":
  print("Consul Env KV root directory setup")
else:
  print("Consul Env KV root directory setup failed")

#Creating Consul Policy for Env KV
resp=[]
payload={"Name": envContext+"-policy", "Rules": "key_prefix \""+envProfile+"/"+envContext+"/\" { policy = \"write\" } key_prefix \"\" { policy = \"read\"}"}
url='https://'+consulHost+'/v1/acl/policy?token='+orchToken
res=requests.put(url, data=json.dumps(payload))
if res.status_code == 200:
  resp=json.loads(res.content.decode("utf-8"))
  policyId=resp['ID']
  policyName=resp['Name']
  print("Consul Env Policy Setup - PolicyID: "+policyId+" PolicyName: "+policyName)
  #Creating Consul Token for Env
  resp=[]
  payload={"Description": envContext+" env token","Policies": [{"ID": policyId},{"Name":policyName}],"Local": False}
  url='https://'+consulHost+'/v1/acl/token?token='+orchToken
  res=requests.put(url, data=json.dumps(payload))
  if res.status_code == 200:
    resp=json.loads(res.content.decode("utf-8"))
    print("Consul Env Token Created : ","SecretID: "+resp['SecretID']," AccessorId: "+resp['AccessorID'])
    envData={"Env": envContext, "PolicyId": policyId, "AccessorId": resp['AccessorID']}
    fileName="outputs/"+envProfile+"-"+envContext+".json"
    f=open(fileName, "w")
    f.write(json.dumps(envData))
  else:
    print("Consul Env Token Creation Failed")
else:
  print("Consul Env Policy Setup Failed")

#Sample invocation - envsetup.py <envprofile> <envname> <env-consul-host> <env-orchestrator-consul-token>
#Sample invocation - envsetup.py int mcom-100 consul-int.tbe.zeus.fds.com ****-****
