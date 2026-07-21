import os
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME   = os.getenv("DB_NAME",   "login_app")

client             = MongoClient(MONGO_URI)
db                 = client[DB_NAME]
users_collection              = db["users"]
scraped_collection            = db["scraped_data"]
recipes_collection            = db["scrape_recipes"]
method_health_collection      = db["method_health"]
registration_attempts_collection = db["registration_attempts"]
recipes_collection.create_index([("owner", 1), ("name", 1)], unique=True)
registration_attempts_collection.create_index("at", expireAfterSeconds=3600)

"""
schema is flexible not compulsory 
const userSchema = new mongoose.Schema({
   username: String,
   password: String,
   age: Number
})
"""   