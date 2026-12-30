from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .core.database import init_db
from .core.config import CORS_ORIGINS
from .api.routes import router

@asynccontextmanager
async def lifespan(app:FastAPI):
    init_db()
    yield

app=FastAPI(title='Multi-Market Quant Research API',version='0.1.0',description='Local research and simulated paper platform. Live execution is disabled.',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=CORS_ORIGINS,allow_credentials=False,allow_methods=['GET','POST'],allow_headers=['*'])
app.include_router(router)

@app.get('/')
def root(): return {"name":"Multi-Market Quant","api":"/docs","mode":"LOCAL_RESEARCH_AND_PAPER","live_trading_enabled":False}
