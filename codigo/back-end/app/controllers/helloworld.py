from fastapi import APIRouter

router = APIRouter(tags=["Estado"])


@router.get("/helloworld")
def hello_world() -> dict[str, str]:
    return {"message": "Hello World"}
