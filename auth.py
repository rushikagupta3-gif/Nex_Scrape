#Module to keep the password secure
import bcrypt
# Connects to mongo db user connection
from db import users_collection

#Function used to create a user account takes username and password as inputs
def register_user(username, password):
    if users_collection.find_one({"username": username}):
        return False, "Username already exists!"
    #changes the password to a secrete code
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    users_collection.insert_one({"username": username, "password": hashed})
    return True, "Account created!"

#Cheks if the user is loged in take the username,the password first encriptes the password and checks
def login_user(username, password):
    user = users_collection.find_one({"username": username})
    if not user:
        return False, "User not found. Please create an account."
    if bcrypt.checkpw(password.encode(), user["password"]):
        return True, "Verified!"
    return False, "Wrong password."

# checks if user exists then changes the password
def reset_password(username, new_password):
    user = users_collection.find_one({"username": username})
    if not user:
        return False, "Username not found."
    hashed = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt())
    users_collection.update_one({"username": username}, {"$set": {"password": hashed}})
    return True, "Password reset successfully!"