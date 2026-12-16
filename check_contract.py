"""Run from either Helpdesk directory with its own Python environment."""
from pathlib import Path
import os, sys, tempfile
sys.path.insert(0,str(Path.cwd()))
from app import tickets
from app.seed import initialize
from app.db import connection
from app.security import Session
from app.models import ProfileFields, TicketUpdate

def count_checks(operation, session, ticket_id, **kwargs):
    calls = []
    def trace(frame, event, arg):
        if event == 'call' and frame.f_code is tickets.accessible_ticket.__code__:
            calls.append((frame.f_locals['ticket_id'],frame.f_locals['user']['id']))
    saved=sys.getprofile()
    try:
        sys.setprofile(trace)
        result=operation(ticket_id=ticket_id, session=session, **kwargs)
    finally:
        sys.setprofile(saved)
    assert result['owner_id']==session.user['id']
    return result, calls.count((ticket_id,session.user['id']))

def run():
    initialize()
    with connection() as db:
        user=dict(db.execute("SELECT id, login, display_name, role FROM users WHERE login='alice'").fetchone())
        tid=db.execute("SELECT min(id) FROM tickets WHERE owner_id=?", (user['id'],)).fetchone()[0]
    session=Session(user,'','')
    before,read=count_checks(tickets.get_ticket,session,tid)
    updated,edit=count_checks(tickets.update_ticket,session,tid,payload=TicketUpdate(title="Проверка печати"))
    assert updated['title']=="Проверка печати"
    print('IDOR  /  '+Path.cwd().name)
    print(f"Заявитель: {user['login']}    Заявка № {tid}    Владелец: {user['login']}")
    print('Число вызовов accessible_ticket для этой заявки')
    print(f'  get_ticket      чтение         {read}')
    print(f'  update_ticket   изменение      {edit}')
    print('Проверка прав: '+('вызвана в обеих операциях' if read and edit else 'нет вызова в одной или обеих операциях' if read or edit else 'нет вызовов в обеих операциях'))
    print('---')
    fields=list(ProfileFields.model_json_schema(mode='validation')['properties'])
    allowed=['display_name']
    assert ProfileFields(display_name='Анна').display_name=='Анна'
    print('Mass Assignment  /  '+Path.cwd().name)
    print('Модель профиля: ProfileFields')
    print('Поля по контракту:   '+', '.join(allowed))
    print('Поля входной схемы:  '+', '.join(fields))
    print('Лишние поля:         '+(', '.join(sorted(set(fields)-set(allowed))) or 'нет'))
    print('Состав полей: '+('соответствует контракту' if set(fields)==set(allowed) else 'не соответствует контракту'))

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['HELPDESK_DATA_DIR']=tmp
        run()
