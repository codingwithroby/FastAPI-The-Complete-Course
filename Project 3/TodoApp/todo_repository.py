from typing import Annotated
from fastapi import HTTPException, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Todos
from .database import SessionLocal

class TodoRequest(BaseModel):
    title: str = Field(min_length=3)
    description: str = Field(min_length=3, max_length=100)
    priority: int = Field(gt=0, lt=6)
    complete: bool

TodoId = Annotated[int, Path(gt=0)]

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

db_dependency = Annotated[Session, Depends(get_db)]

def get_todo(todo_id: int, db: db_dependency)-> Todos:
    todo = db.query(Todos).filter(Todos.id == todo_id).first()
    if todo is  None:
        raise HTTPException(status_code=404, detail='Todo not found.')
    return todo

def get_todos(db: db_dependency) -> list[Todos]:
    return list(db.scalars(select(Todos)))

def create_todo(db: db_dependency, todo_request: TodoRequest) -> None:
    todo_model = Todos(**todo_request.model_dump())
    db.add(todo_model)
    db.commit()

def update_todo(db: db_dependency, todo_id: TodoId, todo_request: TodoRequest):
    todo_model = db.query(Todos).filter(Todos.id == todo_id).first()
    if todo_model is None:
        raise HTTPException(status_code=404, detail="Todo not found.")

    todo_model.title = todo_request.title
    todo_model.description = todo_request.description
    todo_model.priority = todo_request.priority
    todo_model.complete = todo_request.complete

    db.add(todo_model)
    db.commit()

def delete_todo(db: db_dependency, todo_id: TodoId):
    todo_model = db.query(Todos).filter(Todos.id == todo_id).first()
    if todo_model is None:
        raise HTTPException(status_code=404, detail="Todo not found.")
    db.query(Todos).filter(Todos.id == todo_id).delete()
    db.commit()