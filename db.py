import os
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME   = os.getenv("DB_NAME",   "login_app")

client             = MongoClient(MONGO_URI)
db                 = client[DB_NAME]
users_collection   = db["users"]
scraped_collection = db["scraped_data"]

"""
schema is flexible not compulsory 
const userSchema = new mongoose.Schema({
   username: String,
   password: String,
   age: Number
})
"""   