        import {workspace} from '../workspace.js';
        import {el} from '../dom.js';

        const page = {
  "title": "替料制单与称重核销",
  "module": "替料制单与核销",
  "caption": "替料制单与核销",
  "detail": "替代批必须满足同一香型和标签声明。保留克数之和等于工台称量需求。",
  "path": "/blend_cards",
  "columns": [
    {
      "name": "code",
      "label": "编号"
    },
    {
      "name": "order_ref",
      "label": "实际订单"
    },
    {
      "name": "sheet",
      "label": "耗量凭证"
    },
    {
      "name": "lots",
      "label": "批号及保留克数"
    },
    {
      "name": "grams",
      "label": "出库累计 g"
    },
    {
      "name": "labels",
      "label": "沿用的标签原文"
    },
    {
      "name": "state",
      "label": "制单状态"
    },
    {
      "name": "review_state",
      "label": "复查状态"
    },
    {
      "name": "review_reason",
      "label": "拦下原因"
    }
  ],
  "layout": "flip",
  "view": "table",
  "actions": [
    {
      "name": "allocate",
      "label": "签发替料制单",
      "path": "/blend_cards/allocate",
      "fields": [
        {
          "name": "code",
          "label": "制单号",
          "kind": "text",
          "initial": "BC-024"
        },
        {
          "name": "sheet",
          "label": "耗量评估单",
          "kind": "text",
          "initial": "LS-024"
        },
        {
          "name": "lots",
          "label": "实物批与保留克数",
          "kind": "json",
          "initial": [
            {
              "lot": "LT-A1",
              "grams": 150
            },
            {
              "lot": "LT-A2",
              "grams": 230
            }
          ]
        }
      ],
      "help": "分配成功才会保留库存；发现标签冲突时订单冻结。",
      "roles": [
        "reviewer"
      ],
      "success": "已写入"
    },
    {
      "name": "close_weighing",
      "label": "扣料核销",
      "path": "/blend_cards/close-weighing",
      "fields": [
        {
          "name": "code",
          "label": "制单号",
          "kind": "text",
          "initial": "BC-024"
        }
      ],
      "help": "核销后减实物库存和已保留克数，不能重复扣料。复查中的制单会暂停扣料。",
      "roles": [
        "reviewer"
      ],
      "success": "已写入"
    },
    {
      "name": "recheck_estimate",
      "label": "按最新含水重算",
      "path": "/blend_cards/recheck-estimate",
      "fields": [
        {
          "name": "code",
          "label": "复查中制单号",
          "kind": "text",
          "initial": "BC-024"
        }
      ],
      "help": "以参考批最新含水率让模型重算领料克数；任务完成后到下方提交复查结果。",
      "roles": [
        "operator",
        "reviewer"
      ],
      "success": "已写入"
    },
    {
      "name": "recheck",
      "label": "提交复查结果",
      "path": "/blend_cards/recheck",
      "fields": [
        {
          "name": "code",
          "label": "复查中制单号",
          "kind": "text",
          "initial": "BC-024"
        },
        {
          "name": "token",
          "label": "后台模型任务号",
          "kind": "token",
          "initial": ""
        }
      ],
      "help": "克数不变且用料批符合原替料规则才放行；含水再次更新时旧结果失效。",
      "roles": [
        "reviewer"
      ],
      "success": "已放行"
    }
  ]
};

        export const {title} = page;
        export const key = "blend_cards";
        export async function render(root, role) {
          await workspace(root, role, page);

        }
