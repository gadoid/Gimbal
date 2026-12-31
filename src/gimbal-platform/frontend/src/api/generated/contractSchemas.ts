// 由 scripts/gen_frontend_contract.py 从 backend/contract/openapi.json
// 生成 —— 勿手改;单源事实在后端契约快照(gen_api_contract.py)。
// 切片 14(三类空间):ProjectContext / AccountCombo / RunScheme 三族
// 响应模型 + 模块面配置模型的 JSON Schema(draft 2020-12,OpenAPI
// 3.1 同方言),ref 闭包随种子收齐;ref 已重写为 #/$defs 指针。
// 消费方:validateContract.ts(ajv;devDependency,仅测试引用)。

export const CONTRACT_SCHEMA_DOC =
  {
    "$defs": {
      "AccountComboCapabilities": {
        "description": "账户组合的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的\n``account_combo``):与改 / 删 / 设默认三个端点的门同一次登记。被方案引用\n的组合删不掉是资源态,不进位 —— 位仍为真,端点回 409\n``account_combo_in_use``。被**配置**引用的组合改 / 换默认归项目管理员\n(改造计划 S09 评审项):非管理员的 ``edit`` 位为假,端点回 403。",
        "properties": {
          "delete": {
            "title": "Delete",
            "type": "boolean"
          },
          "edit": {
            "title": "Edit",
            "type": "boolean"
          },
          "setDefault": {
            "title": "Setdefault",
            "type": "boolean"
          }
        },
        "required": [
          "edit",
          "delete",
          "setDefault"
        ],
        "title": "AccountComboCapabilities",
        "type": "object"
      },
      "AccountComboConfigRef": {
        "description": "引用这份(参与者)组合的执行配置:哪一套、它的哪些服务条目。",
        "properties": {
          "configId": {
            "title": "Configid",
            "type": "integer"
          },
          "configName": {
            "title": "Configname",
            "type": "string"
          },
          "services": {
            "items": {
              "type": "string"
            },
            "title": "Services",
            "type": "array"
          }
        },
        "required": [
          "configId",
          "configName",
          "services"
        ],
        "title": "AccountComboConfigRef",
        "type": "object"
      },
      "AccountComboCreate": {
        "properties": {
          "description": {
            "default": "",
            "maxLength": 2048,
            "title": "Description",
            "type": "string"
          },
          "entries": {
            "items": {
              "$ref": "#/$defs/ComboEntry"
            },
            "maxItems": 64,
            "title": "Entries",
            "type": "array"
          },
          "isDefault": {
            "default": false,
            "title": "Isdefault",
            "type": "boolean"
          },
          "kind": {
            "default": "service_alias",
            "title": "Kind",
            "type": "string"
          },
          "name": {
            "maxLength": 64,
            "minLength": 1,
            "title": "Name",
            "type": "string"
          }
        },
        "required": [
          "name"
        ],
        "title": "AccountComboCreate",
        "type": "object"
      },
      "AccountComboSchemeRef": {
        "properties": {
          "comboId": {
            "title": "Comboid",
            "type": "integer"
          },
          "scenarioId": {
            "title": "Scenarioid",
            "type": "string"
          },
          "scenarioName": {
            "title": "Scenarioname",
            "type": "string"
          },
          "schemeId": {
            "title": "Schemeid",
            "type": "string"
          },
          "schemeName": {
            "title": "Schemename",
            "type": "string"
          }
        },
        "required": [
          "comboId",
          "schemeId",
          "schemeName",
          "scenarioId",
          "scenarioName"
        ],
        "title": "AccountComboSchemeRef",
        "type": "object"
      },
      "AccountComboUpdate": {
        "description": "整体替换式 PATCH。None = 不改;entries 显式给值(含 [])则整体\n替换 —— 替换后逐条过保存面校验,条目有实质变化 revision +1。代次\n(``kind``)创建时定下,不可改:条目按行自己的代次校验。",
        "properties": {
          "description": {
            "anyOf": [
              {
                "maxLength": 2048,
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Description"
          },
          "entries": {
            "anyOf": [
              {
                "items": {
                  "$ref": "#/$defs/ComboEntry"
                },
                "maxItems": 64,
                "type": "array"
              },
              {
                "type": "null"
              }
            ],
            "title": "Entries"
          },
          "name": {
            "anyOf": [
              {
                "maxLength": 64,
                "minLength": 1,
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Name"
          }
        },
        "title": "AccountComboUpdate",
        "type": "object"
      },
      "AccountComboView": {
        "properties": {
          "capabilities": {
            "anyOf": [
              {
                "$ref": "#/$defs/AccountComboCapabilities"
              },
              {
                "type": "null"
              }
            ]
          },
          "configReferenceCount": {
            "default": 0,
            "title": "Configreferencecount",
            "type": "integer"
          },
          "configs": {
            "items": {
              "$ref": "#/$defs/AccountComboConfigRef"
            },
            "title": "Configs",
            "type": "array"
          },
          "description": {
            "default": "",
            "title": "Description",
            "type": "string"
          },
          "entries": {
            "items": {
              "$ref": "#/$defs/ComboEntry"
            },
            "title": "Entries",
            "type": "array"
          },
          "id": {
            "title": "Id",
            "type": "integer"
          },
          "isDefault": {
            "title": "Isdefault",
            "type": "boolean"
          },
          "kind": {
            "default": "service_alias",
            "title": "Kind",
            "type": "string"
          },
          "name": {
            "title": "Name",
            "type": "string"
          },
          "projectId": {
            "title": "Projectid",
            "type": "integer"
          },
          "referenceCount": {
            "default": 0,
            "title": "Referencecount",
            "type": "integer"
          },
          "revision": {
            "title": "Revision",
            "type": "integer"
          },
          "schemes": {
            "items": {
              "$ref": "#/$defs/AccountComboSchemeRef"
            },
            "title": "Schemes",
            "type": "array"
          },
          "system": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "System"
          }
        },
        "required": [
          "id",
          "projectId",
          "name",
          "isDefault",
          "revision",
          "entries"
        ],
        "title": "AccountComboView",
        "type": "object"
      },
      "ComboEntry": {
        "anyOf": [
          {
            "required": [
              "alias"
            ]
          },
          {
            "required": [
              "participants"
            ]
          }
        ],
        "description": "组合条目。原有组合:``{service, alias}``(一条一服务);参与者组合:\n``{service, participants}``(参与者键 → 身份条目名)。``alias`` 与\n``participants`` 按代次二选一 —— 哪一种由行的 ``kind`` 定,不在这里收窄:\n空串/形状违例由服务层统一给出 422(域码归一,而非 pydantic 校验清单)。\n「两样至少带一样」只写进契约 schema(``anyOf`` 各自 required),运行时不另\n校验 —— 加了就是通用 422 清单,不再是域码;前端的契约校验器据此拒绝\n两样都不带的条目。",
        "properties": {
          "alias": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Alias"
          },
          "participants": {
            "anyOf": [
              {
                "additionalProperties": {
                  "type": "string"
                },
                "type": "object"
              },
              {
                "type": "null"
              }
            ],
            "title": "Participants"
          },
          "service": {
            "title": "Service",
            "type": "string"
          }
        },
        "required": [
          "service"
        ],
        "title": "ComboEntry",
        "type": "object"
      },
      "ComboEntryDiagnosis": {
        "properties": {
          "alias": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Alias"
          },
          "aliasRegistered": {
            "default": false,
            "title": "Aliasregistered",
            "type": "boolean"
          },
          "baseMatch": {
            "default": false,
            "title": "Basematch",
            "type": "boolean"
          },
          "instanceCount": {
            "default": 0,
            "title": "Instancecount",
            "type": "integer"
          },
          "myAccountsLoaded": {
            "default": false,
            "title": "Myaccountsloaded",
            "type": "boolean"
          },
          "ok": {
            "default": false,
            "title": "Ok",
            "type": "boolean"
          },
          "participantKey": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Participantkey"
          },
          "projectAccountsAvailable": {
            "default": false,
            "title": "Projectaccountsavailable",
            "type": "boolean"
          },
          "service": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Service"
          },
          "system": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "System"
          }
        },
        "title": "ComboEntryDiagnosis",
        "type": "object"
      },
      "DataSetSelection": {
        "description": "行级数据集选择(spec v3 §4):datasetId + rowIndexes(0-based,\n与编辑器行号一致;缺省/空 = 整库)。RunRequest/RunScheme 的权威\n选择键;旧 dataSetIds 保留为兼容读(两键同发本键优先)。",
        "properties": {
          "datasetId": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Datasetid",
            "type": "string"
          },
          "rowIndexes": {
            "items": {
              "type": "integer"
            },
            "title": "Rowindexes",
            "type": "array"
          }
        },
        "required": [
          "datasetId"
        ],
        "title": "DataSetSelection",
        "type": "object"
      },
      "ExecConfigCapabilities": {
        "description": "项目执行配置的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的\n``exec_config``):与改 / 删 / 设默认三个端点的门同一次登记。被订阅绑定的\n行删不掉是资源态,不进位(端点回 409 ``exec_config_in_use``)。",
        "properties": {
          "delete": {
            "title": "Delete",
            "type": "boolean"
          },
          "edit": {
            "title": "Edit",
            "type": "boolean"
          },
          "setDefault": {
            "title": "Setdefault",
            "type": "boolean"
          }
        },
        "required": [
          "edit",
          "delete",
          "setDefault"
        ],
        "title": "ExecConfigCapabilities",
        "type": "object"
      },
      "ExecConfigView": {
        "properties": {
          "capabilities": {
            "anyOf": [
              {
                "$ref": "#/$defs/ExecConfigCapabilities"
              },
              {
                "type": "null"
              }
            ]
          },
          "description": {
            "default": "",
            "title": "Description",
            "type": "string"
          },
          "id": {
            "title": "Id",
            "type": "integer"
          },
          "isDefault": {
            "title": "Isdefault",
            "type": "boolean"
          },
          "name": {
            "title": "Name",
            "type": "string"
          },
          "revision": {
            "default": 0,
            "title": "Revision",
            "type": "integer"
          },
          "scope": {
            "default": "user",
            "title": "Scope",
            "type": "string"
          },
          "systems": {
            "items": {
              "$ref": "#/$defs/SystemSubConfig"
            },
            "title": "Systems",
            "type": "array"
          },
          "tags": {
            "items": {
              "type": "string"
            },
            "title": "Tags",
            "type": "array"
          }
        },
        "required": [
          "id",
          "name",
          "isDefault",
          "systems"
        ],
        "title": "ExecConfigView",
        "type": "object"
      },
      "ProbeContextIn": {
        "description": "探测上下文入参(草稿探测,不落库):``name`` 缺省跳过候选探测;\nentries 至多 64(与组合条目上限同)。``kind`` = 草稿的代次:同名候选\n得是同代次、签名一致才算可复用(缺省原有组合;未知的 422)。",
        "properties": {
          "entries": {
            "items": {
              "$ref": "#/$defs/ProbeEntry"
            },
            "maxItems": 64,
            "title": "Entries",
            "type": "array"
          },
          "kind": {
            "default": "service_alias",
            "title": "Kind",
            "type": "string"
          },
          "name": {
            "anyOf": [
              {
                "maxLength": 64,
                "minLength": 1,
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Name"
          }
        },
        "title": "ProbeContextIn",
        "type": "object"
      },
      "ProbeContextOut": {
        "properties": {
          "entries": {
            "items": {
              "$ref": "#/$defs/ComboEntryDiagnosis"
            },
            "title": "Entries",
            "type": "array"
          },
          "exactMatch": {
            "default": false,
            "title": "Exactmatch",
            "type": "boolean"
          },
          "matchingComboId": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Matchingcomboid"
          },
          "nameExists": {
            "default": false,
            "title": "Nameexists",
            "type": "boolean"
          },
          "projectId": {
            "title": "Projectid",
            "type": "integer"
          }
        },
        "required": [
          "projectId"
        ],
        "title": "ProbeContextOut",
        "type": "object"
      },
      "ProbeEntry": {
        "description": "探测草稿的一条条目(与 :class:`ComboEntry` 同形:原有组合带 alias,\n参与者组合带 participants)。",
        "properties": {
          "alias": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Alias"
          },
          "participants": {
            "anyOf": [
              {
                "additionalProperties": {
                  "type": "string"
                },
                "type": "object"
              },
              {
                "type": "null"
              }
            ],
            "title": "Participants"
          },
          "service": {
            "title": "Service",
            "type": "string"
          }
        },
        "required": [
          "service"
        ],
        "title": "ProbeEntry",
        "type": "object"
      },
      "ProjectConfigurationSummary": {
        "description": "§9 ProjectConfigurationSummary:非秘密配置摘要(不返回秘密)。",
        "properties": {
          "defaultEnvironmentId": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Defaultenvironmentid"
          },
          "defaultEnvironmentName": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Defaultenvironmentname"
          }
        },
        "title": "ProjectConfigurationSummary",
        "type": "object"
      },
      "ProjectContextOut": {
        "description": "§9 ProjectContext:前端 ProjectLayout 的统一上下文入口。\n\neffectivePermissions = 表 C 的项目级行为投影(``project_behaviors()``,\n已按生命周期冻结)—— 项目内动作的唯一出口;capabilities = 容器能力\n矩阵(§7)。不返回秘密或全部对象级权限;行上的按钮读行能力位,对象\n状态约束由资源接口及后端实时判断。``myRole`` 只用于展示与筛选文案。\n``entries`` = 新入口在本项目的开放状态(S15;与 capabilities 分开:\n那个是容器能做什么,这个是本次放量开到哪)。",
        "properties": {
          "capabilities": {
            "additionalProperties": {
              "type": "boolean"
            },
            "title": "Capabilities",
            "type": "object"
          },
          "configuration": {
            "$ref": "#/$defs/ProjectConfigurationSummary"
          },
          "effectivePermissions": {
            "additionalProperties": {
              "type": "boolean"
            },
            "title": "Effectivepermissions",
            "type": "object"
          },
          "entries": {
            "$ref": "#/$defs/ProjectEntriesOut"
          },
          "id": {
            "title": "Id",
            "type": "integer"
          },
          "isDefault": {
            "title": "Isdefault",
            "type": "boolean"
          },
          "kind": {
            "title": "Kind",
            "type": "string"
          },
          "myRole": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Myrole"
          },
          "name": {
            "title": "Name",
            "type": "string"
          },
          "status": {
            "title": "Status",
            "type": "string"
          },
          "uid": {
            "title": "Uid",
            "type": "string"
          }
        },
        "required": [
          "id",
          "uid",
          "kind",
          "name",
          "isDefault",
          "status",
          "effectivePermissions",
          "capabilities",
          "configuration",
          "entries"
        ],
        "title": "ProjectContextOut",
        "type": "object"
      },
      "ProjectEntriesOut": {
        "description": "新入口按本项目的开放状态(改造计划 S15;``services/entry_flags``):不是\n授权,只决定界面走哪套规则、后端认不认新请求面。\n\ncontractV2 = 新工作选择(新版交互契约 v2:跟随项目默认时完整换用 + 预检\n证据链);schemeBatch = 同场景多方案的批量发起(要求 v2 也开,否则恒假);\nschemeEdit = 新方案编辑(新界面 + 新编辑命令 PATCH;关 = 兼容区整稿保存)。",
        "properties": {
          "contractV2": {
            "title": "Contractv2",
            "type": "boolean"
          },
          "schemeBatch": {
            "title": "Schemebatch",
            "type": "boolean"
          },
          "schemeEdit": {
            "title": "Schemeedit",
            "type": "boolean"
          }
        },
        "required": [
          "contractV2",
          "schemeBatch",
          "schemeEdit"
        ],
        "title": "ProjectEntriesOut",
        "type": "object"
      },
      "ProjectSettingsOut": {
        "description": "§9 ProjectConfigurationSummary 的可写面(默认环境唯一写面)。\n名称/描述等元数据仍走 ``PATCH /projects/{id}``(切片 7 裁定)。",
        "properties": {
          "defaultEnvironmentId": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Defaultenvironmentid"
          },
          "defaultEnvironmentName": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Defaultenvironmentname"
          },
          "joinMode": {
            "anyOf": [
              {
                "enum": [
                  "apply",
                  "direct"
                ],
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Joinmode"
          },
          "projectId": {
            "title": "Projectid",
            "type": "integer"
          }
        },
        "required": [
          "projectId"
        ],
        "title": "ProjectSettingsOut",
        "type": "object"
      },
      "RunScheme": {
        "description": "场景级运行方案(工作台一等实体,plate 零感知,spec §4)。\n\n/run-schemes CRUD(方案唯一读写面)的请求/响应 wire 契约;\nisDefault/options(M10 RunOptions)为工作台键。",
        "properties": {
          "accountComboId": {
            "anyOf": [
              {
                "minimum": 1.0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Accountcomboid"
          },
          "dataSetIds": {
            "items": {
              "type": "string"
            },
            "title": "Datasetids",
            "type": "array"
          },
          "dataSetSelection": {
            "items": {
              "$ref": "#/$defs/DataSetSelection"
            },
            "title": "Datasetselection",
            "type": "array"
          },
          "execConfigId": {
            "anyOf": [
              {
                "minimum": 1.0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Execconfigid"
          },
          "expectedRevision": {
            "anyOf": [
              {
                "minimum": 1.0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Expectedrevision"
          },
          "injectionEntryIds": {
            "items": {
              "type": "string"
            },
            "title": "Injectionentryids",
            "type": "array"
          },
          "isDefault": {
            "default": false,
            "title": "Isdefault",
            "type": "boolean"
          },
          "logSub": {
            "title": "Logsub"
          },
          "name": {
            "maxLength": 64,
            "minLength": 1,
            "title": "Name",
            "type": "string"
          },
          "options": {
            "additionalProperties": true,
            "title": "Options",
            "type": "object"
          },
          "serviceBindings": {
            "additionalProperties": {
              "$ref": "#/$defs/ServiceBinding"
            },
            "title": "Servicebindings",
            "type": "object"
          }
        },
        "required": [
          "name"
        ],
        "title": "RunScheme",
        "type": "object"
      },
      "RunSchemeOut": {
        "additionalProperties": true,
        "description": "方案读面响应模型(0071:从通用 object 改为带字段;payload\n投影的 options 形状随行,extra 放行)。schemeUid 是身份比较的\n唯一键(§11.5)。",
        "properties": {
          "accountComboId": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Accountcomboid"
          },
          "compatKind": {
            "enum": [
              "new",
              "compat"
            ],
            "title": "Compatkind",
            "type": "string"
          },
          "compatReasons": {
            "items": {
              "enum": [
                "pin",
                "combo",
                "bindings",
                "blocked"
              ],
              "type": "string"
            },
            "title": "Compatreasons",
            "type": "array"
          },
          "execConfigId": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Execconfigid"
          },
          "isDefault": {
            "title": "Isdefault",
            "type": "boolean"
          },
          "name": {
            "title": "Name",
            "type": "string"
          },
          "repairReason": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Repairreason"
          },
          "repairStatus": {
            "title": "Repairstatus",
            "type": "string"
          },
          "revision": {
            "title": "Revision",
            "type": "integer"
          },
          "schemeId": {
            "title": "Schemeid",
            "type": "string"
          },
          "schemeUid": {
            "title": "Schemeuid",
            "type": "string"
          }
        },
        "required": [
          "schemeUid",
          "schemeId",
          "name",
          "isDefault",
          "repairStatus",
          "revision",
          "compatKind"
        ],
        "title": "RunSchemeOut",
        "type": "object"
      },
      "SchemeEditIn": {
        "additionalProperties": true,
        "description": "新编辑命令的请求体(改造计划 S10):必带实体 + 修订;开放字段四选若干\n(没给的不动)。绑定三字段与别的字段先收下来(``extra=\"allow\"``),由\n``scheme_store.check_edit_fields`` 422 点名 —— 绑定只能经旧整稿 PUT /\n修复命令改,不走这条命令。只认 wire 名(camelCase)。",
        "properties": {
          "dataSetSelection": {
            "anyOf": [
              {
                "items": {
                  "$ref": "#/$defs/DataSetSelection"
                },
                "type": "array"
              },
              {
                "type": "null"
              }
            ],
            "title": "Datasetselection"
          },
          "expectedRevision": {
            "minimum": 1.0,
            "title": "Expectedrevision",
            "type": "integer"
          },
          "expectedSchemeUid": {
            "maxLength": 64,
            "minLength": 1,
            "title": "Expectedschemeuid",
            "type": "string"
          },
          "injectionEntryIds": {
            "anyOf": [
              {
                "items": {
                  "type": "string"
                },
                "type": "array"
              },
              {
                "type": "null"
              }
            ],
            "title": "Injectionentryids"
          },
          "name": {
            "anyOf": [
              {
                "maxLength": 64,
                "minLength": 1,
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Name"
          },
          "options": {
            "anyOf": [
              {
                "additionalProperties": true,
                "type": "object"
              },
              {
                "type": "null"
              }
            ],
            "title": "Options"
          }
        },
        "required": [
          "expectedSchemeUid",
          "expectedRevision"
        ],
        "title": "SchemeEditIn",
        "type": "object"
      },
      "ServiceBinding": {
        "additionalProperties": false,
        "description": "服务键 → 别名(authz M2a S6,consolidated §4.1「方案只做选择,\n不存值」):``{\"alias\": \"fin-maker\"}`` = 服务键 ``fin`` 用别名\n``fin-maker`` —— 条目默认与 carry 别名键随之切换;地址只由环境\n决定(同基础服务校验在 ``service_aliases.validate_binding_aliases``)。\n\n``url`` / ``authAlias`` 已退役 → 422 ``binding_field_retired``;\n其它未知键 422(extra=forbid)。",
        "properties": {
          "alias": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Alias",
            "type": "string"
          }
        },
        "required": [
          "alias"
        ],
        "title": "ServiceBinding",
        "type": "object"
      },
      "SystemSubConfig": {
        "description": "按系统的子配置(§4:多系统混合编排下每组配置的组成单元)。",
        "properties": {
          "aliases": {
            "description": "本配置采用的调用身份条目名(圈定即承诺:非空 = 执行白名单生效,取用集须 ⊆ 圈定集,否则 409;空 = 未圈定不校验)",
            "items": {
              "maxLength": 128,
              "minLength": 1,
              "type": "string"
            },
            "maxItems": 64,
            "title": "Aliases",
            "type": "array"
          },
          "bindings": {
            "additionalProperties": {
              "maxLength": 128,
              "minLength": 1,
              "type": "string"
            },
            "description": "{身份面(别名全名): 条目名} —— 覆盖条目解析序的配置层",
            "maxProperties": 64,
            "propertyNames": {
              "maxLength": 128,
              "minLength": 1
            },
            "title": "Bindings",
            "type": "object"
          },
          "carryOverrides": {
            "additionalProperties": {
              "anyOf": [
                {
                  "$ref": "#/$defs/_CarryEntryValue"
                },
                {
                  "$ref": "#/$defs/_CarryEntryRemoved"
                },
                {
                  "type": "string"
                },
                {
                  "type": "null"
                }
              ]
            },
            "description": "{字段: 条目} —— 该系统在此业务过程下带的参数;条目 = {\"value\": <JSON>}(null = 显式注入 JSON null) | {\"removed\": true}(墓碑 = 删除此坐标,计划切片 5严格 union);存量裸形(字符串/ null)兼容读写",
            "maxProperties": 64,
            "propertyNames": {
              "maxLength": 255,
              "minLength": 1
            },
            "title": "Carryoverrides",
            "type": "object"
          },
          "carryRemovals": {
            "description": "§11.4 remove 指针(JSON Pointer,相对该服务对象: /headers/legacy 删除该键)—— 值覆盖后按序执行;被删键从生效 carry 对象消失且不回填,高层值覆盖可重新定义",
            "items": {
              "maxLength": 255,
              "minLength": 1,
              "type": "string"
            },
            "maxItems": 64,
            "title": "Carryremovals",
            "type": "array"
          },
          "comboRef": {
            "anyOf": [
              {
                "minimum": 1.0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "description": "引用的参与者组合 id(仅 mode = reference;只许项目配置引用本项目的参与者组合,否则 422)",
            "title": "Comboref"
          },
          "mode": {
            "default": "direct",
            "description": "direct = 直接配置(缺省,不带键);reference = 引用参与者组合 comboRef,与组合的差异写 overrides",
            "enum": [
              "direct",
              "reference"
            ],
            "title": "Mode",
            "type": "string"
          },
          "overrides": {
            "additionalProperties": {
              "type": "string"
            },
            "description": "引用模式下与组合的差异 {参与者键: 身份条目名};键须是组合在该服务上声明的参与者(422 exec_config_override_orphaned)",
            "maxProperties": 64,
            "title": "Overrides",
            "type": "object"
          },
          "participants": {
            "additionalProperties": {
              "type": "string"
            },
            "description": "{参与者键: 身份条目名} —— 步骤按「参与者 × 基础服务」引用的标签解析到的条目;基础服务 = 本条的 service",
            "maxProperties": 64,
            "title": "Participants",
            "type": "object"
          },
          "service": {
            "description": "目录服务名(分组键)",
            "maxLength": 128,
            "minLength": 1,
            "title": "Service",
            "type": "string"
          }
        },
        "required": [
          "service"
        ],
        "title": "SystemSubConfig",
        "type": "object"
      },
      "_CarryEntryRemoved": {
        "additionalProperties": false,
        "description": "墓碑:``{\"removed\": true}``(计划切片 5 请求形状表)。",
        "properties": {
          "removed": {
            "const": true,
            "title": "Removed",
            "type": "boolean"
          }
        },
        "required": [
          "removed"
        ],
        "title": "_CarryEntryRemoved",
        "type": "object"
      },
      "_CarryEntryValue": {
        "additionalProperties": false,
        "description": "值行:``{\"value\": <JSON>}``(removed 显式 false 或缺省)。",
        "properties": {
          "removed": {
            "const": false,
            "default": false,
            "title": "Removed",
            "type": "boolean"
          },
          "value": {
            "title": "Value"
          }
        },
        "required": [
          "value"
        ],
        "title": "_CarryEntryValue",
        "type": "object"
      }
    },
    "$id": "gimbal-contract-schemas",
    "$schema": "https://json-schema.org/draft/2020-12/schema"
  } as const

export type ContractSchemaName = keyof typeof CONTRACT_SCHEMA_DOC['$defs']
