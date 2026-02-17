import asyncio
import json
import logging
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from . import models, database
from .config import settings
import redis.asyncio as redis

# --- parametri worker ---
BATCH_SIZE = 50        
POLLING_INTERVAL = 0.01

# --- LOGGING ---
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Worker")

# --- REDIS CONFIG ---
REDIS_HOST = settings.REDIS_HOST
REDIS_PORT = settings.REDIS_PORT
QUEUE_NAME = "orders_queue"


# BUSINESS LOGIC 
async def process_order(session: AsyncSession, order_data: dict) -> bool:
    user_id = order_data["owner_id"]
    asset = order_data["asset"]
    order_type = order_data["type"]
    
    # Conversione sicura per calcoli finanziari
    amount = Decimal(str(order_data["amount"]))
    price = Decimal(str(order_data["price"]))
    total = amount * price

    # 1. LOCK PESSIMISTICO (SELECT ... FOR UPDATE)
    q_eur = select(models.Wallet).where(
        models.Wallet.owner_id == user_id, 
        models.Wallet.currency == "EUR"
    ).with_for_update()
    
    q_asset = select(models.Wallet).where(
        models.Wallet.owner_id == user_id, 
        models.Wallet.currency == asset
    ).with_for_update()

    res_eur = await session.execute(q_eur)
    res_asset = await session.execute(q_asset)

    wallet_eur = res_eur.scalar_one_or_none()
    wallet_asset = res_asset.scalar_one_or_none()

    if not wallet_eur or not wallet_asset:
        logger.error(f"❌ Wallet mancanti per user {user_id}")
        return False

    # 2. LOGICA DI SCAMBIO
    if order_type == "BUY":
        if wallet_eur.balance < total:
            return False # No fondi
        wallet_eur.balance -= total
        wallet_asset.balance += amount

    elif order_type == "SELL":
        if wallet_asset.balance < amount:
            return False # No crypto
        wallet_asset.balance -= amount
        wallet_eur.balance += total

    # 3. SALVATAGGIO TRANSAZIONE
    new_order = models.Order(
        wallet_id=wallet_asset.id,
        asset=asset,
        amount=amount,
        type=order_type,
        price=price,
        status="COMPLETED"
    )
    session.add(new_order)
    return True


# WORKER LOOP 
async def run_worker():
    logger.info(f"🚀 Worker avviato! Batch: {BATCH_SIZE} | Polling: {POLLING_INTERVAL}s")
    
    r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0, decode_responses=True)
    
    while True:
        try:
            # 1. PRELIEVO BATCH 
            orders_to_process = []
            for _ in range(BATCH_SIZE):
                raw_order = await r.rpop(QUEUE_NAME)
                if raw_order:
                    orders_to_process.append(json.loads(raw_order))
                else:
                    break

            # 2. SE CODA VUOTA, DORMI
            if not orders_to_process:
                await asyncio.sleep(POLLING_INTERVAL)
                continue

            # 3. ESECUZIONE SU DB (TRANSAZIONE UNICA)
            logger.info(f"⚙️ Processando batch di {len(orders_to_process)} ordini...")
            
            async with database.SessionLocal() as session:
                async with session.begin(): # Apre transazione + Commit automatico alla fine
                    
                    success_count = 0
                    rejected_count = 0
                    error_count = 0
                    
                    for order in orders_to_process:
                        try:
                            result = await process_order(session, order)
                            
                            if result:
                                success_count += 1
                            else:
                                rejected_count += 1
                                
                        except Exception as e:
                            logger.error(f"❌ Errore logica ordine: {e}")
                            error_count += 1
                
                # Niente commit manuale qui, lo fa session.begin()

            # 4. LOGGING
            logger.info(
                f"✅ Batch completato. "
                f"Totale: {len(orders_to_process)} | "
                f"OK: {success_count} | "
                f"NoFondi: {rejected_count} | "
                f"ErroriSys: {error_count}"
            )

        except Exception as e:
            logger.critical(f"⚠️ Critical Worker Error: {e}")
            await asyncio.sleep(2)

if __name__ == "__main__":
    asyncio.run(run_worker())