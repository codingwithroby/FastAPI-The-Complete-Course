from typing import Annotated
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from fastapi import Depends, APIRouter, Response
from starlette import status
from ..models import Todos
from ..database import SessionLocal
from ..todo_repository import get_todos, get_todo, create_todo, delete_todo, update_todo

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

db_dependency = Annotated[Session, Depends(get_db)]


class TodoRequest(BaseModel):
    title: str = Field(min_length=3)
    description: str = Field(min_length=3, max_length=100)
    priority: int = Field(gt=0, lt=6)
    complete: bool

@router.get("/", status_code=status.HTTP_200_OK)
async def read_all(todos: Annotated[Todos, Depends(get_todos)]):
    return todos

@router.get("/todo/{todo_id}", status_code=status.HTTP_200_OK)
async def read_todo(todo: Annotated[Todos, Depends(get_todo)]):
    return todo

@router.post("/todo",
          status_code=status.HTTP_201_CREATED,
          dependencies=[Depends(create_todo)]
          )
async def create_todo():
    return Response(status_code=status.HTTP_201_CREATED)


@router.put("/todo/{todo_id}",
         status_code=status.HTTP_204_NO_CONTENT,
         dependencies=[Depends(update_todo)]
         )
async def update_todo():
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.delete("/todo/{todo_id}",
            status_code=status.HTTP_204_NO_CONTENT,
            dependencies=[Depends(delete_todo)]
            )
async def delete_todo():
    return Response(status_code=status.HTTP_204_NO_CONTENT)