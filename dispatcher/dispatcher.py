import asyncio 
import httpx 
import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from prometheus_client import start_http_server, Gauge


app = FastAPI()
request_Queue = asyncio.Queue()
backend_url = os.getenv("BACKEND_URL", "http://localhost:8001/infer" )
Queue_length_gauge = Gauge("request_queue_length", "Length of the request queue")

                
class IngressRequest(BaseModel):
    data: str


@app.post("/infer")
async def ingress_handler(request: IngressRequest):
    loop = asyncio.get_running_loop()
    response_future=loop.create_future()
    payload= {"data": request.data}
    
    await request_Queue.put ((payload,response_future))
    Queue_length_gauge.set(request_Queue.qsize())
    result,status= await response_future
    if status != 200:
        raise HTTPException(status_code=status, detail=result)

    return result
    

async def dispatcher_worker():
    async with httpx.AsyncClient() as client:
        while True:
            payload,response_future = await request_Queue.get()
            Queue_length_gauge.set(request_Queue.qsize())
            try:
                response = await client.post(backend_url, json=payload, timeout=10.0)
                response_future.set_result((response.json(),response.status_code))
            except Exception as e:
                response_future.set_result(({"error": f"Backend communication failed: {str(e)}"}, 502))
            finally:
                request_Queue.task_done()
                Queue_length_gauge.set(request_Queue.qsize())
                


@app.on_event("startup")
def startup_event():
    start_http_server(8000)
    asyncio.create_task(dispatcher_worker())
    
    