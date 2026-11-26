from sqlalchemy import Boolean, CheckConstraint, Column, Float, ForeignKey, Integer, JSON, String, Table

from core.db import metadata


blend_cards = Table('blend_cards', metadata,
    Column('code', String(64), primary_key=True),
    Column('order_ref', String(64), ForeignKey('scent_orders.code'), nullable=False, unique=True),
    Column('sheet', String(64), ForeignKey('loss_sheets.code'), nullable=False, unique=True),
    Column('lots', JSON, nullable=False),
    Column('grams', Integer, nullable=False),
    Column('labels', JSON, nullable=False),
    Column('state', String(160), nullable=False),
    # 复查状态独立于制单生命周期：复查中的制单暂停扣料，但已占料照留。
    Column('review_state', String(16), nullable=False, server_default='正常'),
    Column('review_reason', String(160), nullable=True),
    # 放行时各用料批与参考批的含水版本快照，核销据此确认含水未再次更新。
    Column('review_basis', JSON, nullable=True),
    CheckConstraint("state in ('已保留','已核销')"),
    CheckConstraint("review_state in ('正常','复查中','已放行')"),
    CheckConstraint('grams > 0'),
)
