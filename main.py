from datetime import datetime, timezone

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    Request,
    status
)

from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import IntegrityError

from database import engine, Base, get_db
from models import Student, Classroom
from schemas import (
    StudentCreate,
    StudentUpdate,
    StudentResponse,
    ResponseSchema
)


# Tạo bảng
Base.metadata.create_all(bind=engine)


app = FastAPI(
    title="Student Management API",
    description="API quản lý sinh viên",
    version="1.0.0"
)


# =========================
# RESPONSE HELPER
# =========================

def response_api(
    status_code: int,
    message: str,
    data,
    error,
    path: str
):
    return {
        "statusCode": status_code,
        "message": message,
        "data": data,
        "error": error,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "path": path
    }


# =========================
# GLOBAL EXCEPTION HANDLER
# =========================

@app.exception_handler(HTTPException)
async def http_exception_handler(
    request: Request,
    exc: HTTPException
):
    return response_api(
        status_code=exc.status_code,
        message=str(exc.detail),
        data=None,
        error={
            "detail": str(exc.detail)
        },
        path=request.url.path
    )


@app.exception_handler(Exception)
async def global_exception_handler(
    request: Request,
    exc: Exception
):
    return response_api(
        status_code=500,
        message="Đã xảy ra lỗi server",
        data=None,
        error={
            "detail": str(exc)
        },
        path=request.url.path
    )


# =========================
# 1. GET /students
# =========================

@app.get(
    "/students",
    response_model=ResponseSchema,
    status_code=status.HTTP_200_OK,
    tags=["Students"]
)
def get_students(
    request: Request,
    keyword: str | None = None,
    class_id: int | None = None,
    db: Session = Depends(get_db)
):

    query = (
        db.query(Student)
        .options(joinedload(Student.classroom))
    )

    # Tìm theo tên, mã sinh viên hoặc email
    if keyword:
        search = f"%{keyword}%"

        query = query.filter(
            (Student.full_name.like(search)) |
            (Student.student_code.like(search)) |
            (Student.email.like(search))
        )

    # Lọc theo class_id
    if class_id is not None:
        query = query.filter(
            Student.class_id == class_id
        )

    students = query.all()

    return response_api(
        status_code=200,
        message="Lấy danh sách sinh viên thành công!",
        data=[
            StudentResponse.model_validate(student)
            for student in students
        ],
        error=None,
        path=request.url.path
    )


# =========================
# 2. GET /students/{id}
# =========================

@app.get(
    "/students/{student_id}",
    response_model=ResponseSchema,
    status_code=status.HTTP_200_OK,
    tags=["Students"]
)
def get_student(
    student_id: int,
    request: Request,
    db: Session = Depends(get_db)
):

    student = (
        db.query(Student)
        .options(joinedload(Student.classroom))
        .filter(Student.id == student_id)
        .first()
    )

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy sinh viên!"
        )

    return response_api(
        status_code=200,
        message="Lấy thông tin sinh viên thành công!",
        data=StudentResponse.model_validate(student),
        error=None,
        path=request.url.path
    )


# =========================
# 3. POST /students
# =========================

@app.post(
    "/students",
    response_model=ResponseSchema,
    status_code=status.HTTP_201_CREATED,
    tags=["Students"]
)
def create_student(
    student_data: StudentCreate,
    request: Request,
    db: Session = Depends(get_db)
):

    # -------------------------
    # Kiểm tra mã sinh viên
    # -------------------------

    student_code_exists = (
        db.query(Student)
        .filter(
            Student.student_code == student_data.student_code
        )
        .first()
    )

    if student_code_exists:
        raise HTTPException(
            status_code=400,
            detail="Mã sinh viên đã tồn tại!"
        )

    # -------------------------
    # Kiểm tra email
    # -------------------------

    email_exists = (
        db.query(Student)
        .filter(
            Student.email == student_data.email
        )
        .first()
    )

    if email_exists:
        raise HTTPException(
            status_code=400,
            detail="Email đã tồn tại!"
        )

    # -------------------------
    # Kiểm tra lớp
    # -------------------------

    classroom = (
        db.query(Classroom)
        .filter(
            Classroom.id == student_data.class_id
        )
        .first()
    )

    if not classroom:
        raise HTTPException(
            status_code=404,
            detail="Lớp học không tồn tại!"
        )

    # -------------------------
    # Kiểm tra trạng thái lớp
    # -------------------------

    if classroom.status != "active":
        raise HTTPException(
            status_code=400,
            detail="Lớp học hiện không hoạt động!"
        )

    # -------------------------
    # Kiểm tra sĩ số
    # -------------------------

    current_students = (
        db.query(Student)
        .filter(
            Student.class_id == classroom.id
        )
        .count()
    )

    if current_students >= classroom.max_students:
        raise HTTPException(
            status_code=400,
            detail="Lớp học đã đủ số lượng sinh viên!"
        )

    # -------------------------
    # Tạo sinh viên
    # -------------------------

    new_student = Student(
        student_code=student_data.student_code,
        full_name=student_data.full_name,
        email=student_data.email,
        age=student_data.age,
        gender=student_data.gender.value,
        class_id=student_data.class_id
    )

    db.add(new_student)
    db.commit()
    db.refresh(new_student)

    # Load classroom sau refresh
    new_student = (
        db.query(Student)
        .options(joinedload(Student.classroom))
        .filter(Student.id == new_student.id)
        .first()
    )

    return response_api(
        status_code=201,
        message="Thêm sinh viên thành công!",
        data=StudentResponse.model_validate(new_student),
        error=None,
        path=request.url.path
    )


# =========================
# 4. PUT /students/{id}
# =========================

@app.put(
    "/students/{student_id}",
    response_model=ResponseSchema,
    status_code=status.HTTP_200_OK,
    tags=["Students"]
)
def update_student(
    student_id: int,
    student_data: StudentUpdate,
    request: Request,
    db: Session = Depends(get_db)
):

    # -------------------------
    # Kiểm tra sinh viên
    # -------------------------

    student = (
        db.query(Student)
        .filter(Student.id == student_id)
        .first()
    )

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy sinh viên!"
        )

    update_data = student_data.model_dump(
        exclude_unset=True
    )

    # -------------------------
    # Kiểm tra mã sinh viên
    # -------------------------

    if "student_code" in update_data:

        student_code_exists = (
            db.query(Student)
            .filter(
                Student.student_code
                == update_data["student_code"],
                Student.id != student_id
            )
            .first()
        )

        if student_code_exists:
            raise HTTPException(
                status_code=400,
                detail="Mã sinh viên đã tồn tại!"
            )


    if "email" in update_data:

        email_exists = (
            db.query(Student)
            .filter(
                Student.email
                == update_data["email"],
                Student.id != student_id
            )
            .first()
        )

        if email_exists:
            raise HTTPException(
                status_code=400,
                detail="Email đã tồn tại!"
            )


    if "class_id" in update_data:

        new_class_id = update_data["class_id"]

        classroom = (
            db.query(Classroom)
            .filter(
                Classroom.id == new_class_id
            )
            .first()
        )

        if not classroom:
            raise HTTPException(
                status_code=404,
                detail="Lớp học mới không tồn tại!"
            )

        if classroom.status != "active":
            raise HTTPException(
                status_code=400,
                detail="Lớp học mới không hoạt động!"
            )

        if new_class_id != student.class_id:

            current_students = (
                db.query(Student)
                .filter(
                    Student.class_id == new_class_id
                )
                .count()
            )

            if current_students >= classroom.max_students:
                raise HTTPException(
                    status_code=400,
                    detail="Lớp học mới đã đủ số lượng sinh viên!"
                )


    for field, value in update_data.items():

        if field == "gender":
            value = value.value

        setattr(
            student,
            field,
            value
        )

    try:
        db.commit()
        db.refresh(student)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=400,
            detail="Dữ liệu cập nhật bị trùng hoặc không hợp lệ!"
        )

    # Load classroom
    student = (
        db.query(Student)
        .options(joinedload(Student.classroom))
        .filter(Student.id == student_id)
        .first()
    )

    return response_api(
        status_code=200,
        message="Cập nhật sinh viên thành công!",
        data=StudentResponse.model_validate(student),
        error=None,
        path=request.url.path
    )