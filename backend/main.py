from fastapi import FastAPI
from backend.models  import Base, engine
from backend.routers import load, dq, anomaly, harmoniser

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Pricing Case Study API")


app.include_router(load.router)
app.include_router(dq.router)
app.include_router(anomaly.router)
app.include_router(harmoniser.router)