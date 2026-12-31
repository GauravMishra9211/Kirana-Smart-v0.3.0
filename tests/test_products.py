from io import BytesIO
import sqlite3
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from PIL import Image
from app.main import create_app
from app.models import Product, Batch

SAMPLE = {'sku':'SALT-1KG', 'name_en':'Tata Salt', 'name_hi':'टाटा नमक',
          'category':'Grocery', 'pack_size':'1 kg', 'minimum_stock':5,'target_stock':20}


@pytest.fixture
def setup(tmp_path):
    engine = create_engine(f'sqlite:///{(tmp_path / "test.db").as_posix()}')
    @event.listens_for(engine, 'connect')
    def fk(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    app = create_app(engine, tmp_path / 'photos')
    with TestClient(app) as client:
        yield client, engine, tmp_path / 'photos'
    engine.dispose()


@pytest.fixture
def client(setup):
    return setup[0]


def create(client, **kwargs):
    response = client.post('/api/products', json={**SAMPLE, **kwargs})
    assert response.status_code == 201, response.text
    return response.json()


def test_create_list(client):
    p = create(client)
    assert client.get('/api/products').json()[0]['sku'] == 'SALT-1KG'
    assert client.get(f"/api/products/{p['id']}").json()['name_en'] == 'Tata Salt'


def test_duplicate(client):
    create(client)
    assert client.post('/api/products', json={**SAMPLE,'sku':'salt-1kg'}).status_code == 409


@pytest.mark.parametrize('invalid', [
    {'target_stock':1}, {'minimum_stock':-1}, {'name_en':' '},
    {'unit':'kg'}, {'minimum_stock':10**20}, {'photo_path':'/tmp/a'}
])
def test_invalid(client, invalid):
    assert client.post('/api/products',json={**SAMPLE, **invalid}).status_code == 422


def test_dashboard(client):
    create(client)
    r = client.get('/?lang=hi')
    assert 'टाटा नमक' in r.text
    assert 'सामान की सूची' in client.get('/').text
    assert 'Tata Salt' in client.get('/?lang=en').text
    assert 'Product catalogue' in client.get('/?lang=en').text


def test_search_and_category(client):
    create(client)
    create(client, sku='MAGGI', name_en='Maggi', name_hi='मैगी', category='Snacks')
    assert len(client.get('/api/products',params={'q':'टाटा'}).json()) == 1
    assert len(client.get('/api/products',params={'q':'salt'}).json()) == 1
    assert len(client.get('/api/products',params={'category':'Snacks'}).json()) == 1
    assert client.get('/api/products',params={'q':'%'}).json() == []
    assert client.get('/api/products',params={'status':'unknown'}).status_code == 422


def test_patch_and_thresholds(client):
    p = create(client)
    uri = f"/api/products/{p['id']}"
    r = client.patch(uri, json={'name_en':'Salt updated','minimum_stock':8})
    assert r.status_code == 200
    assert r.json()['name_en'] == 'Salt updated' and r.json()['target_stock'] == 20
    assert client.patch(uri,json={'minimum_stock':30}).status_code == 422
    assert client.patch(uri,json={'unit':None}).status_code == 422
    assert client.patch(uri,json={'does_not_exist':1}).status_code == 422


def test_archive_restore(client):
    p = create(client)
    uri = f"/api/products/{p['id']}"
    assert client.delete(uri).status_code == 204
    assert client.get('/api/products').json() == []
    assert client.get('/api/products?status=archived').json()[0]['active'] is False
    assert client.post(uri+'/restore').json()['active'] is True
    assert client.get('/api/products').json()[0]['id'] == p['id']


def test_stock_guards(setup):
    client, engine, _ = setup
    p = create(client)
    with Session(engine) as db:
        db.add(Batch(product_id=p['id'], batch_number='A', quantity=3, cost_paise=2000, sell_paise=2300, mrp_paise=2500))
        db.commit()
    uri = f"/api/products/{p['id']}"
    assert client.delete(uri).status_code == 409
    assert client.patch(uri,json={'unit':'g'}).status_code == 409


def test_catalogues(client):
    supplier = client.post('/api/suppliers',json={'name':'Distributor','phone':'9876543210'}).json()
    assert supplier['id']
    assert client.put(f"/api/suppliers/{supplier['id']}",json={'name':'New Distributor'}).status_code == 200
    p = create(client,supplier_id=supplier['id'])
    catalog = client.get('/api/categories').json()
    assert catalog[0]['name_en'] == 'Grocery'
    assert client.post('/api/categories',json={'name_en':'grocery'}).status_code == 409
    assert client.put(f"/api/categories/{catalog[0]['id']}",json={'name_en':'Groceries','name_hi':'किराना'}).status_code == 200
    assert client.get(f"/api/products/{p['id']}").json()['category'] == 'Groceries'
    assert client.patch(f"/api/products/{p['id']}",json={'supplier_id':999}).status_code == 422
    assert client.patch(f"/api/products/{p['id']}",json={'supplier_id':None}).json()['supplier_id'] is None


def test_photo_lifecycle(setup):
    client, _, photos = setup
    p = create(client)
    uri = f"/api/products/{p['id']}/photo"
    blob = BytesIO()
    Image.new('RGB',(1200,600),'green').save(blob,format='PNG')
    img = blob.getvalue()
    r = client.post(uri,files={'photo':('test.png', img, 'image/png')})
    assert r.status_code == 200, r.text
    path = r.json()['photo_path']
    stored = photos / path.split('/')[-1]
    assert stored.exists() and client.get(path).status_code == 200
    with Image.open(stored) as actual:
        assert actual.format == 'JPEG' and actual.width == 1000
    assert client.post(uri,files={'photo':('bad.jpg', b'not an image','image/jpeg')}).status_code == 422
    assert client.post(uri,files={'photo':('large.jpg', b'x'*(5*1024*1024+1),'image/jpeg')}).status_code == 413
    new = client.post(uri,files={'photo':('test.png', img, 'image/png')}).json()['photo_path']
    assert new != path and not stored.exists()
    assert client.delete(uri).status_code == 204
    assert client.get(new).status_code == 404


def test_pages(client):
    p = create(client)
    assert client.get('/products/new').status_code == 200
    assert client.get(f"/products/{p['id']}/edit").status_code == 200
    assert client.get('/manage').status_code == 200
    assert client.get('/static/app.js').status_code == 200
    assert client.get('/products/999/edit').status_code == 404


def test_upgrade_day1_database(tmp_path):
    path = tmp_path / 'old.db'
    with sqlite3.connect(path) as conn:
        conn.execute('''CREATE TABLE products (
        id INTEGER PRIMARY KEY, sku VARCHAR(64) UNIQUE NOT NULL, name_en VARCHAR(150) NOT NULL,
        name_hi VARCHAR(150) NOT NULL, category VARCHAR(80) NOT NULL, pack_size VARCHAR(50) NOT NULL,
        unit VARCHAR(10) NOT NULL, minimum_stock INTEGER NOT NULL, target_stock INTEGER NOT NULL,
        photo_path VARCHAR(255), active BOOLEAN NOT NULL)''')
        conn.execute("INSERT INTO products VALUES (1,'OLD','Old product','','Grocery','1 kg','piece',2,10,NULL,1)")
    engine = create_engine(f'sqlite:///{path.as_posix()}')
    app = create_app(engine, tmp_path / 'photos')
    with TestClient(app) as client:
        assert client.get('/api/products').json()[0]['sku'] == 'OLD'
        assert client.get('/api/categories').json()[0]['name_en'] == 'Grocery'
        assert client.patch('/api/products/1',json={'name_en':'Preserved'}).status_code == 200
    with TestClient(app) as client:
        assert client.get('/api/products').json()[0]['name_en'] == 'Preserved'
    engine.dispose()
