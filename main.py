from http import HTTPStatus
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, Column, Integer, String, Enum
from sqlalchemy.orm import sessionmaker, declarative_base, Session
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, ConfigDict

# ----- Kết nối MySQL -----
# Sửa lại thông tin kết nối MySQL của bạn ở đây
SQLALCHEMY_DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/hospital_db"

engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ----- Model ORM -----
class MedicalDevice(Base):
    __tablename__ = "medical_devices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_code = Column(String(50), unique=True, nullable=False)
    device_name = Column(String(255), nullable=False)
    department = Column(String(100), nullable=False)
    status = Column(Enum("ACTIVE", "INACTIVE", name="device_status"), nullable=False, default="ACTIVE")


# ----- Schemas -----
class MedicalDeviceCreate(BaseModel):
    device_code: str = Field(..., min_length=1)
    device_name: str = Field(..., min_length=3)
    department: str = Field(..., min_length=1)
    status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"


class MedicalDeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_code: str
    device_name: str
    department: str
    status: str


# ----- App -----
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Medical Devices Management API")


def build_response(status_code, message, error, data, path):
    return {
        "statusCode": status_code,
        "message": message,
        "error": error,
        "data": data,
        "path": path,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


# 1 handler duy nhất: mọi lần raise HTTPException đều tự bọc thành 6 trường chuẩn
# đồng thời chặn không cho lộ stack trace lỗi hệ thống ra ngoài
@app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content=build_response(
            exc.status_code, exc.detail, HTTPStatus(exc.status_code).phrase, None, str(request.url.path)
        ),
    )


# ----- POST /devices -----
@app.post("/devices", status_code=201)
def create_device(payload: MedicalDeviceCreate, request: Request, db: Session = Depends(get_db)):
    existing = db.query(MedicalDevice).filter(MedicalDevice.device_code == payload.device_code).first()
    if existing:
        raise HTTPException(status_code=400, detail="Device code already exists")

    new_device = MedicalDevice(
        device_code=payload.device_code,
        device_name=payload.device_name,
        department=payload.department,
        status=payload.status,
    )

    try:
        db.add(new_device)
        db.commit()
        db.refresh(new_device)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Internal server error")

    data = MedicalDeviceResponse.model_validate(new_device).model_dump()
    return build_response(201, "Thêm thiết bị y tế thành công", None, data, str(request.url.path))


# ----- GET /devices -----
@app.get("/devices")
def get_devices(request: Request, db: Session = Depends(get_db)):
    devices = db.query(MedicalDevice).all()
    data = [MedicalDeviceResponse.model_validate(d).model_dump() for d in devices]
    return build_response(200, "Lấy danh sách thiết bị y tế thành công", None, data, str(request.url.path))


# ----- GET /devices/{device_id} -----
@app.get("/devices/{device_id}")
def get_device_detail(device_id: int, request: Request, db: Session = Depends(get_db)):
    device = db.query(MedicalDevice).filter(MedicalDevice.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    data = MedicalDeviceResponse.model_validate(device).model_dump()
    return build_response(200, "Lấy chi tiết thiết bị y tế thành công", None, data, str(request.url.path))