import asyncio
from typing import List
from fastapi import APIRouter, status, HTTPException, Depends
from app.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app import schemas, models, utils, oauth2

router = APIRouter(
    tags=['Orders']
)

@router.post("/deposit", status_code=status.HTTP_201_CREATED, response_model=schemas.OrderResponse)
async def deposit(deposit: schemas.DepositCreate, db: AsyncSession = Depends(get_db), current_user: models.User = Depends(oauth2.get_current_user)):

    #query per recuperare wallet utente
    query = select(models.Wallet).where(models.Wallet.owner_id == current_user.id, models.Wallet.currency == "EUR").with_for_update()
    result = await db.execute(query)
    wallet = result.scalar_one_or_none()

    if not wallet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Impossibile recuperare il wallet EUR associato al tuo account")
    wallet.balance += deposit.amount

    #creo la transazione nella tabella orders
    order = models.Order(
        wallet_id = wallet.id,
        type = "DEPOSIT",
        asset = "EUR",
        amount = deposit.amount,
        price = 1, 
        status = "COMPLETED"
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return order

@router.post("/withdrawal", status_code=status.HTTP_201_CREATED, response_model=schemas.OrderResponse)
async def withdrawal(withdrawal: schemas.WithdrawalCreate, db: AsyncSession = Depends(get_db), current_user: models.User = Depends(oauth2.get_current_user)):

    #query per recuperare wallet utente
    query = select(models.Wallet).where(models.Wallet.owner_id == current_user.id, models.Wallet.currency == "EUR").with_for_update()
    result = await db.execute(query)
    wallet = result.scalar_one_or_none()

    if not wallet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Impossibile recuperare il wallet EUR associato al tuo account")
    if withdrawal.amount > wallet.balance:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail=f"Stai cercando di prelevare più del tuo saldo attuale")
    wallet.balance -= withdrawal.amount

    #creo la transazione nella tabella orders
    order = models.Order(
        wallet_id = wallet.id,
        type = "WITHDRAWAL",
        asset = "EUR",
        amount = withdrawal.amount,
        price = 1,
        status = "COMPLETED"
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return order

@router.post("/trade", status_code=status.HTTP_202_ACCEPTED, response_model=schemas.OrderEnqueued)
async def trade(order: schemas.OrderCreate, current_user: models.User = Depends(oauth2.get_current_user)):

    
    current_price = await utils.get_live_price(order.asset) 

    if not current_price:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Impossibile recuperare il prezzo dell'asset")
    
    #creiamo un dizionario di dati da passare alla coda redis:
    order_data = {
        "owner_id": current_user.id,
        "asset": order.asset,
        "amount": order.amount,
        "type": order.type,
        "price": current_price
    }

    try:
        await utils.push_order_to_queue(order_data)
    except Exception as e:
        # Se Redis è giù, dobbiamo avvisare l'utente 
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, 
                            detail="Il sistema di trading è momentaneamente non disponibile.")

    return {
        "message": "Ordine preso in carico",
        "status": "QUEUED",
        "details": f"Verrà eseguito al prezzo di {current_price}"
    }
