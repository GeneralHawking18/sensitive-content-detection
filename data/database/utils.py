import os

from pymongo import MongoClient

client_tie = os.environ["MONGODB_URI"]
client = MongoClient(client_tie)
print(client)
db = client.db_test
for i in db['testcollection'].find():
    print(i)
