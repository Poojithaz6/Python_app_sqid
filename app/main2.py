from re import fullmatch

from fastapi import FastAPI,HTTPException
from pydantic import BaseModel
from pydantic.v1 import EmailStr


class User(BaseModel):
    full_name:str
    email:EmailStr
    password:str
    terms_accepted:bool
    workspace:str


app=FastAPI()

@app.post("/workspaces")
def accept_details(user:User):
    try:
        if not User.terms_accepted:
            raise HTTPException(status_code=400, detail='Accept terms and conditions')
    return {
        'full_name': User.full_name,
        'email' : User.email,
        'password_hash':User.password,
        'terms_accepteed_at':User.terms_accepted,
        'workspace':User.workspace
    }
