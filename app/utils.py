import asyncio
import time
import random
import os
import json
from decimal import Decimal
from passlib.context import CryptContext
import redis.asyncio as redis # Libreria asincrona per Redis

# --- CONFIGURAZIONE REDIS ---
# Leggiamo l'host dalle variabili d'ambiente. 
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

# Creiamo il pool di connessioni 
redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0, decode_responses=True)


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash(password: str):
    return pwd_context.hash(password)

def verify(password_inserita, hashed_password):
    return pwd_context.verify(password_inserita, hashed_password)

# --- FUNZIONE 1: PREZZO CON CACHING (Cache-Aside Pattern) ---
async def get_live_price(asset: str) -> Decimal:
    """
    Tenta di recuperare il prezzo dalla cache Redis.
    Se fallisce (Cache Miss), simula la chiamata API e salva in cache.
    """
    cache_key = f"price:{asset}"

    # 1. Tentativo di lettura da Redis
    cached_price = await redis_client.get(cache_key)
    
    if cached_price:
        # CACHE HIT: Ritorniamo il valore 
        return Decimal(cached_price)

    # 2. CACHE MISS: Simuliamo la chiamata lenta all'API esterna
    await asyncio.sleep(0.2) 
    
    # Generazione prezzo simulato
    if asset == "BTC":
        price = Decimal(45000 + random.randint(-100, 100))
    elif asset == "EUR":
        price = Decimal(1)
    else:
        raise ValueError(f"Asset '{asset}' non supportato")

    # 3. Scrittura in Cache con TTL (Time To Live)
    # Salviamo il prezzo per 5 secondi. 
    # Per 5 secondi, tutti gli utenti leggeranno questo valore istantaneamente.
    await redis_client.set(cache_key, str(price), ex=1)
    
    return price

# --- FUNZIONE 2: CODA DI MESSAGGI (Producer) ---
async def push_order_to_queue(order_data: dict):
    """
    Serializza l'ordine e lo inserisce nella coda Redis (LPUSH).
    Non scrive sul DB Postgres.
    """
    # Redis vuole stringhe, quindi convertiamo il dict in JSON.
    # Nota: I Decimal non sono serializzabili in JSON standard, li convertiamo in stringa/float
    order_json = json.dumps(order_data, default=str)
    
    # LPUSH: Inserisce in testa alla lista chiamata "orders_queue"
    await redis_client.lpush("orders_queue", order_json)