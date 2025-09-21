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

envFile="outputs/"+envProfile+"-"+envContext+".json"
envRead=open(envFile,"r")
envData=json.loads(envRead.read())
policyId=envData['PolicyId']
tokenAccessId=envData['AccessorId']

#Deleting Namespace
os.system("kubectl delete namespace "+envContext)
print("Env namespace deleted in kubernetes")

#Deleting KV Root for Env
_headers={"X-Consul-Token": orchToken}
url='https://'+consulHost+'/v1/kv/'+envProfile+'/'+envContext+"/"+"?recurse"
res=requests.delete(url, headers=_headers)
if res.status_code == 200 and res.content.decode("utf-8") == "true":
  print("Consul Env Root Directory Cleaned up")
else:
  print("Error Cleaning Up Consul Env Root Directory")

#Deleting Consul Policy for Env KV
url='https://'+consulHost+'/v1/acl/policy/'+policyId+"?token="+orchToken
res=requests.delete(url)
if res.status_code == 200:
  print("Consul Env Policy Deleted")
else:
  print("Consul Env Policy Delete Failed")

#Deleting Consul Token for Env
url='https://'+consulHost+'/v1/acl/token/'+tokenAccessId+"?token="+orchToken
res=requests.delete(url)
if res.status_code == 200:
  print("Consul Env Token Deleted")
else:
  print("Consul Env Token Delete Failed")

#Sample invocation - envremove.py <envprofile> <envname> <env-consul-host> <env-orchestrator-consul-token> <env-policy-id> <env-token-accessor-id>
#Sample invocation - envremove.py int mcom-100 consul-int.tbe.zeus.fds.com ****-**** ****-**** ****-****
