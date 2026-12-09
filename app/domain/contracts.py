PROFILE = {"title": "槐岸听证处·案卷附件纠错索引", "direction": "增量发布、栏目撤回和证据回读",
    "summary": "槐岸公共听证处用公开案号和页码交接陈述附件。办事员必须保留页码修订和前版对照，自动挡住撤回附件，并能批量查证当前给公众的链接。",
    "object": "市政听证陈述的增量扫描附件与逐页更正通知",
    "outcome": "可引用的案号、页段、更正记录及当前可查原件版本",
    "workflow": ["登记案号和附件序号。", "附录扫描进入草稿。", "搜索员按案号词和页码抽查。",
                 "书记员宣布更正并签发新页段。", "只撤回出错附件，其余可继续检索。", "导出精确案号和页码。"]}
RECORDS = [
    {"id": "HX-A1", "docket": "26-H17", "revision": 1, "type": "statement", "state": "public", "title": "market access counts",
     "text": "market gate access count evening", "first": 1, "last": 4},
    {"id": "HX-A2", "docket": "26-H17", "revision": 2, "type": "map", "state": "public", "title": "market access map",
     "text": "market gate access map east entrance", "first": 5, "last": 7},
    {"id": "HX-B1", "docket": "26-H25", "revision": 1, "type": "statement", "state": "public", "title": "market parking statement",
     "text": "market parking fleet overnight", "first": 1, "last": 5},
    {"id": "HX-SEALED", "docket": "26-H17", "revision": 1, "type": "map", "state": "sealed", "title": "market gate access map",
     "text": "private list emergency gate", "first": 8, "last": 9},
]
POLICY = {"minimum_prefix": 3, "maximum_items": 20}
OTHER_POLICY = {"minimum_prefix": 4, "maximum_items": 15}
DEMOS = [({"docket": "26-H17", "text": "market access map"}, "HX-A2"),
         ({"docket": "26-H25", "page": 3}, "HX-B1"),
         ({"docket": "26-H17", "text": "\"gate access\"", "page": 2}, "HX-A1"),
         ({"docket": "26-H17", "text": "private", "page": 8}, None)]
COMMANDS = {"append_exhibit": "登记连续页段且索引生成后上线。", "correct_exhibit": "提交逐页更正并增加附件版号。",
            "withdraw_exhibit": "撤回一份已上线附件，保留历史指针和更正缘由。"}
