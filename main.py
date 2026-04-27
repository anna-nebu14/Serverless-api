
from sqlalchemy.sql.functions import current_user
import schemas
import models
from models import MediaContent,PayoutRequest,PayoutStatus
from fastapi import UploadFile,Response
from fastapi import Request, status, File
from fastapi import FastAPI, Depends, HTTPException, status, Query
from sqlmodel import Session, select, desc , or_
from database import engine, get_session, create_db_and_tables, Base
from models import User, UserCreate
from passlib.context import CryptContext
from sqlalchemy.exc import IntegrityError 
from slowapi import Limiter,_rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from auth import create_access_token
import shutil
import uuid
import os
import auth
from database import get_db
from auth import get_user
import schemas
from sqlalchemy.orm import load_only
from typing import List, Dict, Any

Base.metadata.create_all(bind=engine)


limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Serverless API")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")




@app.on_event("startup")
def on_startup():
    create_db_and_tables()


@app.post("/v1/auth/register")
@limiter.limit("10/hour")
def register(user_data: UserCreate, request: Request, session: Session = Depends(get_session)):
   
    hashed = pwd_context.hash(user_data.password)
    
    
    db_user = User(email=user_data.email, hashed_password=hashed)
    try:
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
        return {"status": "success", "user_id": db_user.id}
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User already exists")

@app.post("/v1/auth/login")
@limiter.limit("20/hour") 
def login(
    request: Request, 
    user_data: UserCreate, 
    session: Session = Depends(get_session)
):

    statement = select(User).where(User.email == user_data.email)
    user = session.exec(statement).first()

    
    if not user or not pwd_context.verify(user_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    access_token = create_access_token(data={"sub": str(user.id)})
    
 
    return {
        "status": "success", 
        "message": "Authenticated", 
        "user_id": user.id,
        "access_token": access_token, 
        "token_type": "bearer"
    }

#STORAGE = "uploaded_content"
@app.post("/v1/content/upload/initiate")
@limiter.limit("50/hour")
async def upload_initiate(request: Request,title:str,incoming_File: UploadFile = File(...),db: Session = Depends(get_db),current_user: models.User = Depends(get_user)):
   # original_name = incoming_File.filename
    #extension = original_name.split(".")[-1] if (".") in original_name else "bin"

    #unique_filename = f"{uuid.uuid4()}.{extension}"
    #base_dir =os.path.dirname(os.path.abspath(__file__))
    #full_save_path = os.path.join(base_dir, STORAGE,unique_filename)

    #os.makedirs(STORAGE, exist_ok=True)
    try: 
        file_bytes = await incoming_File.read()
        #with open(full_save_path, "wb") as local_file:
            #shutil.copyfileobj(incoming_File.file, local_file)
        new_media = models.MediaContent(title = title ,original_filename = incoming_File.filename,file_type=incoming_File.content_type, file_data = file_bytes,user_id=current_user.id)
        db.add(new_media)
        db.commit()
        db.refresh(new_media)
   
        return {
        "status": "success",
       # "message": f"Successfully uploaded '{original_name}'",
        #"saved_as": unique_filename,
        #"location": f"http://127.0.0.1:8000/{full_save_path}"
        "database_id": new_media.id,
        "filename" :new_media.original_filename,
        "message" : "File is now safely inside the database table."
    }
 
    except Exception as error:
        print(f"CRITICAL ERROR: {error}")

        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="We ran into a problem saving your file to our disk."
        )
@app.get("/v1/content/{id}", response_model= schemas.MediaMetadata)
@limiter.limit("500/minute")
async def get_content(id: int,request:Request,db:Session=Depends(get_db)):
    media = db.query(models.MediaContent).options(load_only(models.MediaContent.id,models.MediaContent.title,models.MediaContent.original_filename,models.MediaContent.file_type,models.MediaContent.created_at,models.MediaContent.user_id)).filter(models.MediaContent.id == id).first()
    if media is None:
        raise HTTPException(
            status_code=404,
            detail=f"Content with ID {id} was not found in the database."
        )
    base_url = str(request.base_url).rstrip("/")
    return{
        "id": media.id,
        "title": media.title,
        "original_filename": media.original_filename,
        "created_at": media.created_at,
        "user_id": media.user_id,
        "file_type": media.file_type,
        "urls": {
            "view": f"{base_url}/v1/content/view/{media.id}"
        }
    }

@app.get("/v1/content/view/{id}")
@limiter.limit("500/minute")
async def get_file_raw(id:int,request:Request ,download:bool=False,db:Session=Depends(get_db)):
    media = db.query(models.MediaContent).filter(models.MediaContent.id == id).first()
    if not media or not media.file_data:
        raise HTTPException(
            status_code=404,
            detail=f"Content with ID {id} was not found in the database."
        )
    
    disposition ="attachment" if download else "inline"
    headers = {
        "Content-Disposition":f'{disposition}; filename="{media.original_filename}"'
        
    }
    return Response(content = media.file_data, headers = headers, media_type=media.file_type)


@app.delete("/v1/content/{id}")
@limiter.limit("30/hour")
async def content_delete(id : int, request : Request,db:Session = Depends(get_db),current_user:models.User=Depends(get_user)):
    media = db.query(models.MediaContent).filter(models.MediaContent.id == id).first()
    if not media:
        raise HTTPException(
            status_code=404,
            detail=f"Content with ID {id} was not found in the database."
        )
    if media.user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail=f"Content with ID {id} belongs to another user."
        )
    
    try:
        db.delete(media)
        db.commit()

        return{
            "status": "success",
            "message":f"Content with ID {id}('{media.title}) has been deleted."
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"We ran into a problem deleting your file from our database."
        ) 
REWARD_AMOUNT =1
@app.post("/v1/content/{id}/view")
@limiter.limit("600/minute")
async def record_view_and_reward(id: int, request:Request,db:Session=Depends(get_db),current_user: models.User = Depends(auth.get_user)):
    content = db.query(models.MediaContent).filter(models.MediaContent.id == id).first()
    if not content:
        raise HTTPException(status_code=404, detail = "Content not found")
    already_viewed = db.query(models.ViewLog).filter(models.ViewLog.user_id == current_user.id,models.ViewLog.content_id == id).first()

    if already_viewed:
        return {"status":"success","message":"View logged, but reward already claimed."}
    try:
        new_log = models.ViewLog(user_id=current_user.id,content_id=id)
        db.add(new_log)
        current_user.balance +=REWARD_AMOUNT
        db.commit()
        return{"status":"success","earned":REWARD_AMOUNT,"new_balance":current_user.balance}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail = "Failed to process view")

@app.post("/v1/users/{id}/follow")
@limiter.limit("200/hour")
async def follow_user(id : int, request:Request, db: Session = Depends(get_db),current_user: models.User=Depends(auth.get_user) ):
    if current_user.id==id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail =" You cannot follow yourself.")
    target_user = db.get(models.User,id)
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail ="User not found")    
    statement = select(models.Follow).where(models.Follow.follower_id==current_user.id,models.Follow.following_id==id)
    existing_follow = db.exec(statement).first()
    if existing_follow:
        db.delete(existing_follow)
        db.commit()
        return {"status":"success","message":"Unfollowed Successfully","Following":False}
    new_follow = models.Follow(follower_id=current_user.id,following_id=id)
    db.add(new_follow)
    try:
        db.commit()
        return {"status":"success","message":"Followed Successfully","Following":True}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail = "Failed to process follow")
    return {"status":"success","message":"Followed Successfully","Following":True}

@app.get("/v1/feed", response_model=list[models.MediaContentRead])
@limiter.limit("120/minute")
async def get_personalized_feed(request: Request, offset : int =0, limit: int = Query(default=20, le=100), db: Session =Depends(get_db), current_user:models.User =Depends(auth.get_user)):
    follow_statement= select(models.Follow.following_id).where(models.Follow.follower_id == current_user.id)
    following_ids = db.exec(follow_statement).all()

    if not following_ids:
        feed_query = select(models.MediaContent).order_by(desc(models.MediaContent.created_at))
    else:
        feed_query = select(models.MediaContent).where(models.MediaContent.user_id.in_(following_ids)).order_by(desc(models.MediaContent.created_at))
    feed_items = db.exec(feed_query.offset(offset).limit(limit)).all()
    return feed_items

@app.get("/v1/search")
@limiter.limit("100/minute")
async def search_content(request:Request,q: str=Query(...,min_length=1, description="Search keyword"),db: Session = Depends(get_db),current_user : models.User = Depends(auth.get_user)):
    content_statement = select(models.MediaContent).where(models.MediaContent.title.ilike(f"%{q}%")).limit(10)
    content_results = db.exec(content_statement).all()

    user_statement = select(models.User).where(models.User.email.ilike(f"%{q}%")).limit(10)
    user_results = db.exec(user_statement).all()
    cleaned_content = []
    for item in content_results:
        item_dict = item.model_dump()
        item_dict.pop("file_data", None)  
        cleaned_content.append(item_dict)

    return {
        "query": q,
        "results": { "content": cleaned_content,"users":[{"id":u.id,"email":u.email,"balance":u.balance}for u in user_results]}
    }

@app.get("/v1/wallet/balance")
@limiter.limit("60/minute")
async def get_wallet_balance(request:Request, current_user: models.User= Depends(auth.get_user)):
    return{"email": current_user.email,"balance":current_user.balance,"currency":"Points"}

@app.get("/v1/wallet/history")
@limiter.limit("60/minute")
async def get_wallet_history(request: Request,offset: int=0,limit: int=Query(default=20, le=100),db:Session = Depends(get_db),current_user : models.User = Depends(auth.get_user)):
    statement = (select(models.ViewLog).where(models.ViewLog.user_id == current_user.id).order_by(desc(models.ViewLog.timestamp)).offset(offset).limit(limit))
    history = db.exec(statement).all()
    ledger = []
    for log in history:
        ledger.append({"transaction_id" :log.id,"amount":+1,"type":"reward","description":f"Earned 1 point for viewing content ID{log.content_id}","timestamp":log.timestamp })
    return {"total_balance":current_user.balance,"histor":ledger,"pagination":{"offset":offset,"limit":limit}}
            
@app.post("/v1/wallet/redeem")
@limiter.limit("5/day")
async def redeem_points(request: Request, amount: int, method:str, details: str,db: Session =Depends(get_db), current_user: models.User= Depends(auth.get_user)):
    if not getattr(current_user, 'is_kyc_verified',False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="KYC Verification Required for Redeeming Points")
    #if current_user.balance <amount
      #  raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail = "Insufficient Balance")
        
    if amount <=0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail = "Invalid Amount")
    try:
        db_user = db.query(models.User).filter(models.User.id == current_user.id).with_for_update().first()
        if db_user.balance < amount:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail = "Insufficient Balance")
        db_user.balance -= amount
    

        payout = models.PayoutRequest(
            user_id=db_user.id,
            amount=amount,
            method=method,
            details=details,
            status=models.PayoutStatus.REQUESTED
        )
        db.add(payout)
        db.commit()
        db.refresh(payout)

        return{ "message": "Redemption request submitted successfully","request_id": payout.id,"new_balance": current_user.balance,"status": payout.status}

    except Exception as e:
        db.rollback()
        print(f"CRITICAL ERROR: {e}") 
        raise HTTPException(status_code=500, detail=str(e))
        
    
        