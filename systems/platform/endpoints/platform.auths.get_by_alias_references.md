---
id: platform.auths.get_by_alias_references
type: endpoints
system: platform
service: platform-service
---

# Get References

```gimbal:endpoint
review: reviewed
id: platform.auths.get_by_alias_references
system: platform
service: platform-service
name: Get References
description: "反查面板:谁在用这个账户(ref 条目清单 + 条目名聚合的场景引用)。\n读时实时扫(单一事实源,不建反向索引);场景名按 can_read_scenario\n过滤,剩余 = hidden_count。寻址已由凭证名(alias)改为账户 id(auth_id);\n身份条目已归一 system/envId 坐标(外部定义归一批),字段名为 camelCase。"
binding:
  protocol: http
  method: GET
  path: /api/auths/{auth_id}/references
  auth: bearer
  body_type: none
request: {}
responses:
  "200":
    description: Successful Response
    declarations:
    - name: identityRefs
      path: $.identityRefs
      type: array
      ui_kind: json
      assertable: true
      children:
      - name: aliasName
        path: $.identityRefs.aliasName
        type: string
        required: true
        ui_kind: text
        assertable: true
      - name: baseService
        path: $.identityRefs.baseService
        type: string
        required: true
        ui_kind: text
        assertable: true
      - name: envId
        path: $.identityRefs.envId
        type: integer
        required: true
        ui_kind: number
        assertable: true
      - name: refMode
        path: $.identityRefs.refMode
        type: string
        ui_kind: text
        assertable: true
      - name: refUsername
        path: $.identityRefs.refUsername
        type: string
        ui_kind: text
        assertable: true
    - name: scenarioRefs
      path: $.scenarioRefs
      type: object
      ui_kind: json
      assertable: true
      children:
      - name: hidden_count
        path: $.scenarioRefs.hidden_count
        type: integer
        ui_kind: number
        assertable: true
      - name: visible
        path: $.scenarioRefs.visible
        type: array
        ui_kind: json
        assertable: true
        children:
        - name: kinds
          path: $.scenarioRefs.visible.kinds
          type: array
          required: true
          ui_kind: json
          assertable: true
        - name: name
          path: $.scenarioRefs.visible.name
          type: string
          required: true
          ui_kind: text
          assertable: true
        - name: ownerId
          path: $.scenarioRefs.visible.ownerId
          type: integer
          required: true
          ui_kind: number
          assertable: true
        - name: scenarioId
          path: $.scenarioRefs.visible.scenarioId
          type: string
          required: true
          ui_kind: text
          assertable: true
metadata:
  module: auths
  tags:
  - platform
  owner: gimbal-bootstrap
```
