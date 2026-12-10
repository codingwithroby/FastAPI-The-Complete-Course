from dataclasses import dataclass
from functools import wraps
from inspect import signature
from typing import Callable


@dataclass
class Depends:
    dependency: Callable


def inject(func):
    @wraps(func)
    def wrapper(**context):
        kwargs = {}

        for name, param in signature(func).parameters.items():
            if name in context:
                kwargs[name] = context[name]

            elif isinstance(param.default, Depends):
                dependency = param.default.dependency
                kwargs[name] = inject(dependency)(**context)

            elif param.default is not param.empty:
                kwargs[name] = param.default

            else:
                raise TypeError(f"Cannot resolve: {name}")

        return func(**kwargs)

    return wrapper


database = {
    1: {"id": 1, "name": "Alyce"},
    2: {"id": 2, "name": "Oolong"},
}


def get_user(user_id: int):
    return database[user_id]


def get_user_name(user=Depends(get_user)):
    return user["name"]


@inject
def endpoint(
    user=Depends(get_user),
    name=Depends(get_user_name),
):
    return f"{name} (ID: {user['id']})"


print(endpoint(user_id=1))
print(endpoint(user_id=2))