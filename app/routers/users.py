from typing import List
from fastapi import APIRouter, status, HTTPException, Depends
from app.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app import schemas, models, utils

router = APIRouter(
    tags=['Users']
)

@router.post("/user", status_code=status.HTTP_201_CREATED, response_model=schemas.UserResponse)
async def create_new_user(new_user: schemas.UserCreate, db: AsyncSession = Depends(get_db)):

    
    #controlliamo se utente con questa email esiste già
    query = select(models.User).where(models.User.email == new_user.email)
    result = await db.execute(query)
    existing_account = result.scalar_one_or_none()
    if existing_account:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=f"Esiste già un account con questa email: {new_user.email}")
    
    hashed_password = utils.hash(new_user.password)
    new_user.password = hashed_password
    
    new_user_to_register = models.User(**new_user.model_dump())
    
    #creiamo i due wallet eur e btc per il nostro user
    new_eur_wallet = models.Wallet(
        currency = "EUR",
        balance = "0",
        )
    new_btc_wallet = models.Wallet(
        currency = "BTC",
        balance = "0",
        )
    
    new_user_to_register.wallets.append(new_eur_wallet)
    new_user_to_register.wallets.append(new_btc_wallet)
    db.add(new_user_to_register)
    await db.commit()
    await db.refresh(new_user_to_register)
    
    return new_user_to_register