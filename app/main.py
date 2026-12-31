from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from app.config import ROOT, settings
from app.database import engine, get_db
from app.migrations import initialize_database
from app.models import Product, Category, Supplier
from app.routers.products import router as product_router
from app.routers.catalog import router as catalogue_router
from app.services.catalog import product_query, get_product
from app.translation import translations
from app.routers.stock import router as stock_router
from app.routers.inventory import router as inventory_router
from app.routers.prices import router as price_router
from app.services.photos import PhotoStore


def create_app(db_engine=engine, upload_dir=None):
    """Application factory: tests can supply an isolated database and image folder."""
    directory = Path(upload_dir or ROOT / 'data' / 'uploads')
    if settings.photo_storage == 'local':
        directory.mkdir(parents=True, exist_ok=True)
    photo_store = PhotoStore(directory)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            initialize_database(db_engine)
            yield
        finally:
            photo_store.close()

    app = FastAPI(title=settings.shop_name, version='0.3.0', lifespan=lifespan)
    app.state.photo_store = photo_store

    @app.middleware('http')
    async def require_app_service_auth(request: Request, call_next):
        if (settings.app_env == 'production'
                and request.url.path not in {'/api/health', '/api/ready'}
                and not request.headers.get('x-ms-client-principal')):
            return JSONResponse(status_code=401, content={'detail': 'Authentication required'})
        return await call_next(request)

    if db_engine is not engine:
        def isolated_db():
            with Session(db_engine) as db:
                yield db
        app.dependency_overrides[get_db] = isolated_db

    app.include_router(product_router)
    app.include_router(catalogue_router)
    app.include_router(stock_router)
    app.include_router(inventory_router)
    app.include_router(price_router)
    app.mount('/static', StaticFiles(directory=ROOT / 'app/static'), name='static')
    if settings.photo_storage == 'azure':
        @app.get('/uploads/{filename}')
        def uploaded_photo(filename: str):
            return Response(
                content=photo_store.read(filename),
                media_type='image/jpeg',
                headers={'Cache-Control': 'private, max-age=3600', 'X-Content-Type-Options': 'nosniff'},
            )
    else:
        app.mount('/uploads', StaticFiles(directory=directory), name='uploads')
    templates = Jinja2Templates(directory=ROOT / 'app/templates')

    def render(request, page, lang, **context):
        selected = lang if lang in ('en', 'hi') else request.cookies.get('lang', 'en')
        selected = 'hi' if selected == 'hi' else 'en'
        response = templates.TemplateResponse(
            request=request, name=page,
            context={'t': translations[selected], 'lang': selected, 'shop_name': settings.shop_name, **context}
        )
        response.set_cookie('lang', selected, samesite='lax', max_age=31536000)
        return response

    @app.get('/api/health')
    def health():
        return {'status': 'running'}

    @app.get('/api/ready')
    def readiness(db: Session = Depends(get_db)):
        db.execute(text('SELECT 1'))
        return {'status': 'ready'}

    @app.get('/', response_class=HTMLResponse)
    def dashboard(request: Request, lang: str | None = None, q: str = '',
                  category: str = '', status: Literal['active', 'archived', 'all'] = 'active',
                  db: Session = Depends(get_db)):
        products = db.scalars(product_query(q, category, status)).all()
        categories = db.scalars(select(Category).order_by(Category.name_en)).all()
        # Preserve filter options for legacy labels differing only in capitalization.
        stored_labels = db.scalars(select(Product.category).distinct()).all()
        labels = sorted({c.name_en for c in categories} | set(stored_labels), key=str.casefold)
        category_names = {c.name_en: c.name_hi for c in categories}
        active_count = db.scalar(select(func.count()).select_from(Product).where(Product.active.is_(True)))
        archived_count = db.scalar(select(func.count()).select_from(Product).where(Product.active.is_(False)))
        suppliers = {s.id: s.name for s in db.scalars(select(Supplier)).all()}
        return render(request, 'dashboard.html', lang, products=products, labels=labels,
                      category_names=category_names, suppliers=suppliers, active_count=active_count,
                      archived_count=archived_count, q=q, category=category, status=status)

    def product_form(request, lang, db, product=None):
        return render(request, 'product_form.html', lang, product=product,
                      categories=db.scalars(select(Category).order_by(Category.name_en)).all(),
                      suppliers=db.scalars(select(Supplier).order_by(Supplier.name)).all())

    @app.get('/products/new', response_class=HTMLResponse)
    def add_page(request: Request, lang: str | None = None, db: Session = Depends(get_db)):
        return product_form(request, lang, db)

    @app.get('/products/{product_id}/edit', response_class=HTMLResponse)
    def edit_page(product_id: int, request: Request, lang: str | None = None,
                  db: Session = Depends(get_db)):
        return product_form(request, lang, db, get_product(db, product_id))

    @app.get('/manage', response_class=HTMLResponse)
    def manage_page(request: Request, lang: str | None = None, db: Session = Depends(get_db)):
        return render(request, 'manage.html', lang,
                      categories=db.scalars(select(Category).order_by(Category.name_en)).all(),
                      suppliers=db.scalars(select(Supplier).order_by(Supplier.name)).all())

    return app


app = create_app()
