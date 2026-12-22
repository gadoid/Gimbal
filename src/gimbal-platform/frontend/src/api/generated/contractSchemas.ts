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
        "description": "账户组合的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的\n``account_combo``):与改 / 删 / 设默认三个端点的门同一次登记。被方案引用\n的组合删不掉是资源态,不进位 —— 位仍为真,端点回 409\n``account_combo_in_use``。",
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
        "description": "整体替换式 PATCH。None = 不改;entries 显式给值(含 [])则整体\n替换 —— 替换后逐条过保存面校验,条目有实质变化 revision +1。",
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
        "description": "组合条目:服务键 → 身份条目名(一条一服务)。\n\n字段形状不做 pydantic 级收窄 —— 空串/形状违例由服务层统一给出\n``account_combo_entry_invalid``(422 detail 归一为域码,而非\npydantic 校验清单)。",
        "properties": {
          "alias": {
            "title": "Alias",
            "type": "string"
          },
          "service": {
            "title": "Service",
            "type": "string"
          }
        },
        "required": [
          "service",
          "alias"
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
        "description": "探测上下文入参(草稿探测,不落库):``name`` 缺省跳过候选探测;\nentries 至多 64(与组合条目上限同)。",
        "properties": {
          "entries": {
            "items": {
              "$ref": "#/$defs/ProbeEntry"
            },
            "maxItems": 64,
            "title": "Entries",
            "type": "array"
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
        "properties": {
          "alias": {
            "title": "Alias",
            "type": "string"
          },
          "service": {
            "title": "Service",
            "type": "string"
          }
        },
        "required": [
          "service",
          "alias"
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
        "description": "§9 ProjectContext:前端 ProjectLayout 的统一上下文入口。\n\neffectivePermissions = 表 C 的项目级行为投影(``project_behaviors()``,\n已按生命周期冻结)—— 项目内动作的唯一出口;capabilities = 容器能力\n矩阵(§7)。不返回秘密或全部对象级权限;行上的按钮读行能力位,对象\n状态约束由资源接口及后端实时判断。``myRole`` 只用于展示与筛选文案。",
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
          "configuration"
        ],
        "title": "ProjectContextOut",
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
          "revision"
        ],
        "title": "RunSchemeOut",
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
