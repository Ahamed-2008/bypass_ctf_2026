import sqlite3,sys
c=sqlite3.connect(f'file:{sys.argv[1]}?mode=ro&immutable=1',uri=True); c.text_factory=lambda b:b.decode('utf8','replace')
for p in('page_size','page_count','freelist_count'): print(p,c.execute('pragma '+p).fetchone())
for ty,n,sql in c.execute('select type,name,sql from sqlite_master').fetchall():
    print('\n##',ty,n,sql)
    if ty=='table':
        k=c.execute(f'select count(*) from "{n}"').fetchone()[0]; print('rows',k)
        for x in c.execute(f'select * from "{n}" limit 5'): print('  ',str(x)[:6000 if k<4 else 350])