from sqlalchemy import select

from core.queueing import result, submit
from core.records import get, insert, need, scan, update
from domain.blend_cards_model import blend_cards
from domain.loss_sheets_model import loss_sheets
from domain.powder_lots_model import powder_lots
from domain.scent_orders_model import scent_orders


def label_set(raw):
    need(isinstance(raw,list) and 1<=len(raw)<=8 and
         all(isinstance(label,str) and label.strip()==label and 1<=len(label)<=24 for label in raw),
         '标签声明必须为 1–8 条逐字原文')
    entries = set(raw)
    need(len(entries)==len(raw),'标签原文不能重复')
    return entries


def compatible(order,lot):
    return order['scent']==lot['scent'] and label_set(order['declaration'])==label_set(lot['declaration'])


def material_lines(raw):
    need(isinstance(raw,list) and 1<=len(raw)<=6,'选择 1 至 6 个可称量实物批')
    lines = {}
    for row in raw:
        need(isinstance(row,dict) and set(row)=={'lot','grams'} and isinstance(row['lot'],str)
             and type(row['grams']) is int and row['grams']>0,'每行需批号与正整数克数')
        need(row['lot'] not in lines,'每个实物批只能出现一次')
        lines[row['lot']] = row['grams']
    return lines


def involved_lots(sheet, lines):
    return sorted(set(lines) | {sheet['primary_lot']})


def moisture_basis(lots):
    return {ref: int(row['moisture_version']) for ref, row in lots.items()}


def _lock_lots(conn, sheet, lines):
    return {ref: get(conn, powder_lots, ref, lock=True) for ref in involved_lots(sheet, lines)}


def allocate(conn,data):
    sheet = get(conn,loss_sheets,data.sheet)
    order = get(conn,scent_orders,sheet['order_ref'],lock=True)
    need(order['state']=='待配料','订单状态不允许签发替料制单')
    # Stable lock order prevents concurrent orders sharing multiple powder lots from deadlocking.
    lines = material_lines(data.lots)
    locked = _lock_lots(conn,sheet,lines)
    reference = locked[sheet['primary_lot']]
    mismatch = [ref for ref in lines if not compatible(order,locked[ref])]
    if mismatch:
        reason = '香型或标签声明冲突：'+'、'.join(mismatch)
        update(conn,scent_orders,order['code'],state='已冻结',hold_reason=reason)
        return {'state':'已冻结','order_ref':order['code'],'reason':reason}
    need(all(abs(locked[ref]['moisture']-reference['moisture'])<=1 for ref in lines),
         '替代实物批含水超出参考批 1 个百分点，须按新批耗量重新估算')
    need(sum(lines.values())==sheet['need_g'],'保留克数之和必须等于工台称量需求')
    for ref,grams in lines.items():
        lot = locked[ref]
        need(grams<=lot['batch_grams']-lot['reserved_grams'],f'{ref} 超过实际可用库存')
    # 用复测前的耗量凭证签新单：照常占料签发，但核销前必须按最新含水复查。
    stale = (int(sheet['moisture_version'])!=int(reference['moisture_version'])
             or abs(float(sheet['moisture'])-float(reference['moisture']))>1e-9)
    reason = None
    if stale:
        reason = (f"耗量凭证按 {float(sheet['moisture']):g}% 含水估算，{reference['code']} 已复测为 "
                  f"{float(reference['moisture']):g}%，核销前须复查")[:160]
    for ref,grams in lines.items():
        update(conn,powder_lots,ref,reserved_grams=locked[ref]['reserved_grams']+grams)
    card = insert(conn,blend_cards,code=data.code,sheet=sheet['code'],order_ref=order['code'],lots=data.lots,
                  grams=sum(lines.values()),labels=order['declaration'],state='已保留',
                  review_state='复查中' if stale else '正常',review_reason=reason,
                  review_basis=moisture_basis(locked))
    update(conn,scent_orders,order['code'],state='已制单')
    return card


def retest_moisture(conn,data):
    lot = get(conn,powder_lots,data.code,lock=True)
    need(4<=data.moisture<=20,'复测含水须在 4–20%')
    if float(data.moisture)==float(lot['moisture']):
        return {'code':lot['code'],'state':'未变化','moisture':float(lot['moisture']),
                'moisture_version':int(lot['moisture_version']),'affected':[]}
    version = int(lot['moisture_version'])+1
    update(conn,powder_lots,lot['code'],moisture=float(data.moisture),moisture_version=version)
    # 该批行锁已扣住，并发的制单/核销会在读取时看到新含水；逐张复查未核销的领料单。
    related = {sheet['code']: sheet for sheet in scan(conn,loss_sheets)}
    affected = []
    for card in scan(conn,blend_cards):
        if card['state']!='已保留':
            continue  # 核销先入账的单照原样留档，不复测回写。
        sheet = related[card['sheet']]
        used = set(material_lines(card['lots']))
        if sheet['primary_lot']!=lot['code'] and lot['code'] not in used:
            continue  # 无关单不拦。
        role = '参考批' if sheet['primary_lot']==lot['code'] else '用料批'
        reason = (f"{lot['code']} 复测含水更新为 {float(data.moisture):g}%，其作{role}的领料单暂停扣料，"
                  f"须按最新含水重算")[:160]
        update(conn,blend_cards,card['code'],review_state='复查中',review_reason=reason)
        affected.append(card['code'])
    return {'code':lot['code'],'state':'已入账','moisture':float(data.moisture),
            'moisture_version':version,'affected':affected}


def recheck_estimate(conn,user,data):
    card = get(conn,blend_cards,data.code)
    need(card['state']=='已保留','已核销的领料单原样留档，不再重算')
    need(card['review_state']=='复查中','该领料单当前无需复查')
    order = get(conn,scent_orders,card['order_ref'])
    sheet = get(conn,loss_sheets,card['sheet'])
    reference = get(conn,powder_lots,sheet['primary_lot'])
    return submit(user,{'order_ref':order['code'],'target':order['grams'],'scent':order['scent'],
                        'dryer':order['dryer'],'lot':reference['code'],'moisture':reference['moisture'],
                        'moisture_version':int(reference['moisture_version'])})


def recheck(conn,user,data):
    card = get(conn,blend_cards,data.code)
    order = get(conn,scent_orders,card['order_ref'],lock=True)
    sheet = get(conn,loss_sheets,card['sheet'])
    lines = material_lines(card['lots'])
    # 与核销相同的锁序：订单 → 实物批 → 制单，避免与并发核销交错。
    locked = _lock_lots(conn,sheet,lines)
    card = get(conn,blend_cards,data.code,lock=True)
    need(card['state']=='已保留','已核销的领料单原样留档，不再复查')
    need(card['review_state']=='复查中','该领料单当前无需复查')
    run = result(user,data.token)
    calc,model = run['input'],run['result']
    reference = locked[sheet['primary_lot']]
    need(calc.get('order_ref')==order['code'] and calc.get('lot')==sheet['primary_lot']
         and calc.get('target')==order['grams'],'重算凭证与领料单不一致，旧结果失效，请重新估算')
    need(int(calc.get('moisture_version',-1))==int(reference['moisture_version'])
         and abs(float(calc.get('moisture',-999))-float(reference['moisture']))<=1e-9,
         '含水记录已再次更新，旧结果失效，请重新估算')
    if model['need_g']!=card['grams']:
        reason = f"复测后重算领料 {model['need_g']} g 与原保留 {card['grams']} g 不一致"
        update(conn,blend_cards,card['code'],review_reason=reason[:160])
        return {'released':False,'status':'复查未放行：'+reason+'，须按新克数调整制单'}
    bad = [ref for ref in lines
           if not compatible(order,locked[ref])
           or abs(float(locked[ref]['moisture'])-float(reference['moisture']))>1]
    if bad:
        reason = '用料批香型、标签声明或含水不符：'+'、'.join(bad)
        update(conn,blend_cards,card['code'],review_reason=reason[:160])
        return {'released':False,'status':'复查未放行：'+reason}
    card = update(conn,blend_cards,card['code'],review_state='已放行',review_reason=None,
                  review_basis=moisture_basis(locked))
    return {'released':True,'status':'已放行','card':card}


def finish(conn,code):
    snapshot = get(conn,blend_cards,code)
    order = get(conn,scent_orders,snapshot['order_ref'],lock=True)
    sheet = get(conn,loss_sheets,snapshot['sheet'])
    lines = material_lines(snapshot['lots'])
    # 订单 → 实物批 → 制单的锁序令复测无法在扣料中途改写含水。
    locked = _lock_lots(conn,sheet,lines)
    card = get(conn,blend_cards,code,lock=True)
    need(card['state']=='已保留','每张保留制单仅能核销一次')
    need(material_lines(card['lots'])==lines and card['sheet']==sheet['code'],'制单凭证已变更，请核对后重试')
    need(order['state']=='已制单','订单已变更，请核对制单凭证')
    if card['review_state']=='复查中':
        return {'blocked':card['review_reason'] or '含水复测待复查，扣料已暂停'}
    # 旧制单无含水版本快照（review_basis 为空），仅依复查标记拦截。
    if card['review_basis'] is not None and card['review_basis']!=moisture_basis(locked):
        reason = '含水记录已更新，须复查放行后再扣料'
        update(conn,blend_cards,code,review_state='复查中',review_reason=reason)
        return {'blocked':reason}
    for ref,grams in lines.items():
        lot = locked[ref]
        need(lot['reserved_grams']>=grams and lot['batch_grams']>=grams,'库存保留凭证损坏')
    for ref,grams in lines.items():
        lot = locked[ref]
        update(conn,powder_lots,ref,batch_grams=lot['batch_grams']-grams,reserved_grams=lot['reserved_grams']-grams)
    update(conn,scent_orders,order['code'],state='已核销')
    return update(conn,blend_cards,code,state='已核销')
