-- 增量升级门快照(M7 清理 2026-12-03):交付点 98b57215(alembic 0079_project_bindings;
-- dev 库 2026-12-03 已原地升到该位)的 schema-only 转储 + alembic_version 行。
-- 取自本机 dev 库 gimbal(pg_dump --schema-only --no-owner --no-privileges)
-- —— 真实存量路径(0066→0077 停机原地升级 + 0078/0079 增量升级)的终态,
-- 保真度高于按交付点代码重建;门用 psql 恢复后以当前迁移链 upgrade head
-- 再与当前模型比对。窗口 = 0079 之后的全部迁移(0024–0079 已随发版
-- 收进快照;原 0023 快照退役)。随发版推进:交付后用 dev 库或交付点重建库
-- 重新转储替换本文件。
--
-- PostgreSQL database dump
--


-- Dumped from database version 16.15 (Debian 16.15-1.pgdg13+2)
-- Dumped by pg_dump version 16.15 (Debian 16.15-1.pgdg13+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: pg_trgm; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;


--
-- Name: EXTENSION pg_trgm; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION pg_trgm IS 'text similarity measurement and index searching based on trigrams';


--
-- Name: exec_config_advance_revision(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.exec_config_advance_revision() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
      IF NEW.name IS DISTINCT FROM OLD.name
         OR NEW.payload IS DISTINCT FROM OLD.payload THEN
        NEW.revision := COALESCE(NEW.revision, 0) + 1;
      END IF;
      RETURN NEW;
    END $$;


--
-- Name: execution_guard_once_written(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.execution_guard_once_written() RETURNS trigger
    LANGUAGE plpgsql
    AS $$ BEGIN IF (OLD.source_type IS NOT NULL AND NEW.source_type IS DISTINCT FROM OLD.source_type) OR (OLD.source_id IS NOT NULL AND NEW.source_id IS DISTINCT FROM OLD.source_id) OR (OLD.scenario_id IS NOT NULL AND NEW.scenario_id IS DISTINCT FROM OLD.scenario_id) OR (OLD.project_id_snapshot IS NOT NULL AND NEW.project_id_snapshot IS DISTINCT FROM OLD.project_id_snapshot) OR (OLD.project_uid_snapshot IS NOT NULL AND NEW.project_uid_snapshot IS DISTINCT FROM OLD.project_uid_snapshot) OR (OLD.principal_id_snapshot IS NOT NULL AND NEW.principal_id_snapshot IS DISTINCT FROM OLD.principal_id_snapshot) OR (OLD.subscription_id IS NOT NULL AND NEW.subscription_id IS DISTINCT FROM OLD.subscription_id) OR (OLD.template_id IS NOT NULL AND NEW.template_id IS DISTINCT FROM OLD.template_id) OR (OLD.template_revision IS NOT NULL AND NEW.template_revision IS DISTINCT FROM OLD.template_revision) OR (OLD.exec_config_id IS NOT NULL AND NEW.exec_config_id IS DISTINCT FROM OLD.exec_config_id) OR (OLD.exec_config_revision IS NOT NULL AND NEW.exec_config_revision IS DISTINCT FROM OLD.exec_config_revision) OR (OLD.source_revision IS NOT NULL AND NEW.source_revision IS DISTINCT FROM OLD.source_revision) OR (OLD.launch_id IS NOT NULL AND NEW.launch_id IS DISTINCT FROM OLD.launch_id) OR (OLD.executor_instance_id IS NOT NULL AND NEW.executor_instance_id IS DISTINCT FROM OLD.executor_instance_id) OR (OLD.executor_instance_epoch IS NOT NULL AND NEW.executor_instance_epoch IS DISTINCT FROM OLD.executor_instance_epoch) OR (OLD.executor_run_id IS NOT NULL AND NEW.executor_run_id IS DISTINCT FROM OLD.executor_run_id) OR (OLD.accepted_at IS NOT NULL AND NEW.accepted_at IS DISTINCT FROM OLD.accepted_at) THEN RAISE EXCEPTION 'execution_once_written: once-written column of execution % cannot be changed or cleared', OLD.id USING ERRCODE = '23514'; END IF; RETURN NEW; END; $$;


--
-- Name: integration_template_advance_revision(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.integration_template_advance_revision() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
      IF NEW.name IS DISTINCT FROM OLD.name
         OR NEW.target_type IS DISTINCT FROM OLD.target_type
         OR NEW.scenario_id IS DISTINCT FROM OLD.scenario_id
         OR NEW.suite_id IS DISTINCT FROM OLD.suite_id
         OR NEW.scheme_id IS DISTINCT FROM OLD.scheme_id
         OR NEW.target_system IS DISTINCT FROM OLD.target_system
         OR NEW.trigger_cron IS DISTINCT FROM OLD.trigger_cron
         OR NEW.result_policy IS DISTINCT FROM OLD.result_policy
         OR NEW.card_template IS DISTINCT FROM OLD.card_template
         OR NEW.output_mapping IS DISTINCT FROM OLD.output_mapping
         OR NEW.state_mapping IS DISTINCT FROM OLD.state_mapping
         OR NEW.project_id IS DISTINCT FROM OLD.project_id THEN
        NEW.revision := COALESCE(NEW.revision, 0) + 1;
      END IF;
      RETURN NEW;
    END $$;


--
-- Name: project_admin_invariant(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.project_admin_invariant() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
        IF NEW.kind = 'normal' AND NEW.status = 'active' THEN

    IF EXISTS (SELECT 1 FROM projects p
               WHERE p.id = NEW.id AND p.kind = 'normal'
                 AND p.status = 'active')
       AND NOT EXISTS (
           SELECT 1 FROM project_members m
           JOIN users u ON u.id = m.user_id
           WHERE m.project_id = NEW.id AND m.role = 'admin'
             AND u.is_active AND NOT u.is_system) THEN
        RAISE EXCEPTION
          'project_admin_required: 活跃普通项目须至少一名有效管理员'
          USING ERRCODE = '23514';
    END IF;

        END IF;
        RETURN NULL;
    END $$;


--
-- Name: project_kind_immutable(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.project_kind_immutable() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
        IF NEW.kind IS DISTINCT FROM OLD.kind THEN
            RAISE EXCEPTION
              'project_kind_immutable: kind 创建后不可修改'
              USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END $$;


--
-- Name: project_member_admin_invariant(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.project_member_admin_invariant() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    DECLARE pid int;
    BEGIN
        pid := COALESCE(NEW.project_id, OLD.project_id);

    IF EXISTS (SELECT 1 FROM projects p
               WHERE p.id = pid AND p.kind = 'normal'
                 AND p.status = 'active')
       AND NOT EXISTS (
           SELECT 1 FROM project_members m
           JOIN users u ON u.id = m.user_id
           WHERE m.project_id = pid AND m.role = 'admin'
             AND u.is_active AND NOT u.is_system) THEN
        RAISE EXCEPTION
          'project_admin_required: 活跃普通项目须至少一名有效管理员'
          USING ERRCODE = '23514';
    END IF;

        RETURN NULL;
    END $$;


--
-- Name: project_member_kind_guard(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.project_member_kind_guard() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    DECLARE pk text;
    BEGIN
        SELECT kind INTO pk FROM projects WHERE id = NEW.project_id;
        IF pk IS DISTINCT FROM 'normal' THEN
            RAISE EXCEPTION
              'project_member_kind: kind=% 的项目不落成员行', pk
              USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END $$;


--
-- Name: scenario_advance_revision(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.scenario_advance_revision() RETURNS trigger
    LANGUAGE plpgsql
    AS $$ BEGIN IF to_jsonb(NEW)->'payload' IS DISTINCT FROM to_jsonb(OLD)->'payload' THEN NEW.revision := COALESCE(OLD.revision, 0) + 1; END IF; RETURN NEW; END; $$;


--
-- Name: suite_member_same_zone(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.suite_member_same_zone() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    DECLARE
        s_pid int; s_owner int; c_pid int; c_owner int;
    BEGIN
        SELECT project_id, owner_id INTO s_pid, s_owner
          FROM suites WHERE id = NEW.suite_id;
        SELECT project_id, owner_id INTO c_pid, c_owner
          FROM composer_scenarios WHERE scenario_id = NEW.scenario_id;
        IF (s_pid IS NULL AND c_pid IS NULL) THEN
            IF s_owner IS DISTINCT FROM c_owner THEN
                RAISE EXCEPTION
                  'suite_member_cross_zone: 私有套件只能加入自己的场景';
            END IF;
        ELSIF s_pid IS DISTINCT FROM c_pid THEN
            RAISE EXCEPTION
              'suite_member_cross_zone: 套件与成员场景须同区';
        END IF;
        RETURN NEW;
    END $$;


--
-- Name: user_active_admin_invariant(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.user_active_admin_invariant() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    DECLARE pid int;
    BEGIN
        FOR pid IN SELECT m.project_id FROM project_members m
                   WHERE m.user_id = NEW.id AND m.role = 'admin' LOOP

    IF EXISTS (SELECT 1 FROM projects p
               WHERE p.id = pid AND p.kind = 'normal'
                 AND p.status = 'active')
       AND NOT EXISTS (
           SELECT 1 FROM project_members m
           JOIN users u ON u.id = m.user_id
           WHERE m.project_id = pid AND m.role = 'admin'
             AND u.is_active AND NOT u.is_system) THEN
        RAISE EXCEPTION
          'project_admin_required: 活跃普通项目须至少一名有效管理员'
          USING ERRCODE = '23514';
    END IF;

        END LOOP;
        RETURN NULL;
    END $$;


--
-- Name: user_default_space_invariant(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.user_default_space_invariant() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
        IF NOT NEW.is_system AND NOT EXISTS (
            SELECT 1 FROM projects p
            WHERE p.kind = 'private' AND p.owner_id = NEW.id
              AND p.is_default) THEN
            RAISE EXCEPTION
              'user_default_space_required: 每个非系统用户须至少一个'
              '默认私有空间(%)', NEW.id
              USING ERRCODE = '23514';
        END IF;
        RETURN NULL;
    END $$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: access_token_scopes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.access_token_scopes (
    id bigint NOT NULL,
    token_id bigint NOT NULL,
    alias_name character varying(128),
    auth_id integer,
    CONSTRAINT ck_scope_exactly_one CHECK (((alias_name IS NULL) <> (auth_id IS NULL)))
);


--
-- Name: access_token_scopes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.access_token_scopes_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: access_token_scopes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.access_token_scopes_id_seq OWNED BY public.access_token_scopes.id;


--
-- Name: access_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.access_tokens (
    id bigint NOT NULL,
    principal_id integer NOT NULL,
    kind character varying(16) NOT NULL,
    name character varying(64) DEFAULT ''::character varying NOT NULL,
    token_hash character varying(64) NOT NULL,
    token_hint character varying(16) DEFAULT ''::character varying NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    invalidated_at timestamp with time zone,
    invalidated_reason character varying(16),
    revoked_at timestamp with time zone,
    invalidation_note text,
    last_used_at timestamp with time zone,
    callback_url character varying(512),
    callback_secret text,
    created_by integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    project_id integer,
    holder_pending_id integer,
    CONSTRAINT ck_token_kind_shape CHECK (((((kind)::text = 'personal'::text) AND (principal_id IS NOT NULL) AND (project_id IS NULL)) OR (((kind)::text = 'project'::text) AND (principal_id IS NOT NULL) AND (project_id IS NOT NULL))))
);


--
-- Name: access_tokens_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.access_tokens_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: access_tokens_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.access_tokens_id_seq OWNED BY public.access_tokens.id;


--
-- Name: account_combos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.account_combos (
    id integer NOT NULL,
    project_id integer NOT NULL,
    name character varying(64) NOT NULL,
    description text NOT NULL,
    is_default boolean DEFAULT false NOT NULL,
    payload jsonb NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    updated_by_id integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: account_combos_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.account_combos_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: account_combos_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.account_combos_id_seq OWNED BY public.account_combos.id;


--
-- Name: activity_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.activity_events (
    id bigint NOT NULL,
    actor_id integer,
    kind character varying(64) NOT NULL,
    resource_type character varying(32) NOT NULL,
    resource_id character varying(128) NOT NULL,
    detail jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: activity_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.activity_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: activity_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.activity_events_id_seq OWNED BY public.activity_events.id;


--
-- Name: adaptation_batches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.adaptation_batches (
    batch_id character varying(64) NOT NULL,
    endpoint_id character varying(255) NOT NULL,
    from_version character varying(64) NOT NULL,
    to_version character varying(64) NOT NULL,
    status character varying(16) NOT NULL,
    operator_id integer,
    operator_name character varying(128) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    closed_at timestamp with time zone,
    kind character varying(16) DEFAULT 'carry'::character varying NOT NULL,
    from_revisions jsonb,
    to_revision character varying(64),
    save_mode character varying(16),
    scope jsonb,
    carry_scope character varying(16),
    carry_scope_id integer
);


--
-- Name: adaptation_ops; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.adaptation_ops (
    id bigint NOT NULL,
    batch_id character varying(64) NOT NULL,
    scenario_id character varying(128),
    dataset_id character varying(128),
    op_type character varying(32) NOT NULL,
    payload jsonb NOT NULL,
    status character varying(16) NOT NULL,
    applied_at timestamp with time zone,
    note text
);


--
-- Name: adaptation_ops_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.adaptation_ops_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: adaptation_ops_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.adaptation_ops_id_seq OWNED BY public.adaptation_ops.id;


--
-- Name: adaptation_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.adaptation_snapshots (
    id bigint NOT NULL,
    batch_id character varying(64) NOT NULL,
    entity_type character varying(16) NOT NULL,
    entity_id character varying(128) NOT NULL,
    before_json jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: adaptation_snapshots_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.adaptation_snapshots_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: adaptation_snapshots_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.adaptation_snapshots_id_seq OWNED BY public.adaptation_snapshots.id;


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_logs (
    id bigint NOT NULL,
    actor_id integer,
    actor_name character varying(128) NOT NULL,
    action character varying(64) NOT NULL,
    resource_type character varying(32),
    resource_id character varying(128),
    detail jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: audit_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_logs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: audit_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_logs_id_seq OWNED BY public.audit_logs.id;


--
-- Name: auth_accounts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_accounts (
    id integer NOT NULL,
    owner_id integer,
    project_id integer,
    system character varying(128) NOT NULL,
    env_id integer NOT NULL,
    username character varying(128) NOT NULL,
    password_enc text NOT NULL,
    token_type character varying(32) DEFAULT 'Bearer'::character varying NOT NULL,
    expires_in integer DEFAULT 7200 NOT NULL,
    account_fields jsonb DEFAULT '{}'::jsonb NOT NULL,
    is_default boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    credential_version bigint DEFAULT 0 NOT NULL,
    CONSTRAINT ck_account_owner_xor_project CHECK (((owner_id IS NULL) <> (project_id IS NULL)))
);


--
-- Name: auth_accounts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.auth_accounts_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: auth_accounts_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.auth_accounts_id_seq OWNED BY public.auth_accounts.id;


--
-- Name: board_cards; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.board_cards (
    id integer NOT NULL,
    subject_kind character varying(32) NOT NULL,
    subject_id character varying(255) NOT NULL,
    body text NOT NULL,
    is_root boolean NOT NULL,
    quadrant character varying(16) NOT NULL,
    annotates_node_id character varying(255),
    author_id integer,
    author_name character varying(128) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: board_cards_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.board_cards_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: board_cards_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.board_cards_id_seq OWNED BY public.board_cards.id;


--
-- Name: carry_global_defaults; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.carry_global_defaults (
    id integer NOT NULL,
    field_path character varying(255) NOT NULL,
    value jsonb,
    updated_by_id integer,
    updated_by_name character varying(128) NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    scope character varying(16) DEFAULT 'project'::character varying NOT NULL,
    scope_id integer DEFAULT 0 NOT NULL,
    removed boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_carry_default_tombstone CHECK (((removed AND (value IS NULL)) OR ((NOT removed) AND (value IS NOT NULL))))
);


--
-- Name: carry_global_defaults_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.carry_global_defaults_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: carry_global_defaults_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.carry_global_defaults_id_seq OWNED BY public.carry_global_defaults.id;


--
-- Name: carry_service_bindings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.carry_service_bindings (
    id integer NOT NULL,
    config_key character varying(128) NOT NULL,
    field_path character varying(255) NOT NULL,
    value jsonb,
    updated_by_id integer,
    updated_by_name character varying(128) NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    scope character varying(16) DEFAULT 'project'::character varying NOT NULL,
    scope_id integer DEFAULT 0 NOT NULL,
    instance_env_id integer DEFAULT 0 NOT NULL,
    removed boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_carry_svc_tombstone CHECK (((removed AND (value IS NULL)) OR ((NOT removed) AND (value IS NOT NULL))))
);


--
-- Name: carry_service_bindings_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.carry_service_bindings_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: carry_service_bindings_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.carry_service_bindings_id_seq OWNED BY public.carry_service_bindings.id;


--
-- Name: composer_data_sets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.composer_data_sets (
    id integer NOT NULL,
    dataset_id character varying(128) NOT NULL,
    scenario_id character varying(128) NOT NULL,
    name character varying(255) NOT NULL,
    description text NOT NULL,
    rows jsonb NOT NULL,
    var_unlocks jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    row_count integer GENERATED ALWAYS AS (
CASE
    WHEN (jsonb_typeof(rows) = 'array'::text) THEN jsonb_array_length(rows)
    ELSE 0
END) STORED
);


--
-- Name: composer_data_sets_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.composer_data_sets_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: composer_data_sets_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.composer_data_sets_id_seq OWNED BY public.composer_data_sets.id;


--
-- Name: composer_run_schemes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.composer_run_schemes (
    id integer NOT NULL,
    scheme_id character varying(128) NOT NULL,
    scenario_id character varying(128) NOT NULL,
    name character varying(64) NOT NULL,
    is_default boolean NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    scheme_uid uuid DEFAULT gen_random_uuid() NOT NULL,
    project_id integer NOT NULL,
    account_combo_id integer,
    repair_status character varying(16) DEFAULT 'ready'::character varying NOT NULL,
    repair_reason character varying(32),
    revision integer DEFAULT 1 NOT NULL,
    CONSTRAINT ck_scheme_combo_repair CHECK (((((repair_status)::text = 'ready'::text) AND (repair_reason IS NULL)) OR (((repair_status)::text = 'blocked'::text) AND (account_combo_id IS NULL) AND (repair_reason IS NOT NULL) AND ((repair_reason)::text = ANY ((ARRAY['combo_missing'::character varying, 'combo_cross_zone'::character varying, 'combo_dependency_invalid'::character varying])::text[])))))
);


--
-- Name: composer_run_schemes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.composer_run_schemes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: composer_run_schemes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.composer_run_schemes_id_seq OWNED BY public.composer_run_schemes.id;


--
-- Name: composer_scenarios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.composer_scenarios (
    id integer NOT NULL,
    scenario_id character varying(128) NOT NULL,
    owner_name character varying(128) NOT NULL,
    owner_id integer,
    payload jsonb NOT NULL,
    name character varying(64) GENERATED ALWAYS AS ((((payload -> 'definition'::text) -> 'meta'::text) ->> 'name'::text)) STORED,
    description text GENERATED ALWAYS AS ((((payload -> 'definition'::text) -> 'meta'::text) ->> 'description'::text)) STORED,
    module character varying(64) GENERATED ALWAYS AS ((((payload -> 'definition'::text) -> 'meta'::text) ->> 'module'::text)) STORED,
    author character varying(128) GENERATED ALWAYS AS ((((payload -> 'definition'::text) -> 'meta'::text) ->> 'author'::text)) STORED,
    priority smallint GENERATED ALWAYS AS (((((payload -> 'definition'::text) -> 'meta'::text) ->> 'priority'::text))::integer) STORED,
    system jsonb GENERATED ALWAYS AS ((((payload -> 'definition'::text) -> 'meta'::text) -> 'system'::text)) STORED,
    tags jsonb GENERATED ALWAYS AS ((((payload -> 'definition'::text) -> 'meta'::text) -> 'tags'::text)) STORED,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    forked_from_id character varying(128),
    forked_from_owner_name character varying(128),
    forked_from_at timestamp with time zone,
    project_id integer NOT NULL,
    revision bigint DEFAULT 0 NOT NULL
);


--
-- Name: composer_scenarios_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.composer_scenarios_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: composer_scenarios_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.composer_scenarios_id_seq OWNED BY public.composer_scenarios.id;


--
-- Name: constant_entries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.constant_entries (
    id integer NOT NULL,
    owner_id integer NOT NULL,
    name character varying(64) NOT NULL,
    description character varying(256) NOT NULL,
    entry_kind character varying(16) NOT NULL,
    value jsonb,
    spec jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: constant_entries_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.constant_entries_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: constant_entries_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.constant_entries_id_seq OWNED BY public.constant_entries.id;


--
-- Name: deployments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.deployments (
    id integer NOT NULL,
    base_service character varying(128) NOT NULL,
    env_id integer NOT NULL,
    base_url character varying(512) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: deployments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.deployments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: deployments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.deployments_id_seq OWNED BY public.deployments.id;


--
-- Name: environments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.environments (
    id integer NOT NULL,
    name character varying(64) NOT NULL,
    description character varying(256) NOT NULL,
    owner_id integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    is_default boolean DEFAULT false NOT NULL
);


--
-- Name: environments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.environments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: environments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.environments_id_seq OWNED BY public.environments.id;


--
-- Name: exec_configs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.exec_configs (
    id integer NOT NULL,
    name character varying(64) NOT NULL,
    is_default boolean DEFAULT false NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    principal_id integer,
    project_id integer,
    revision bigint DEFAULT 0 NOT NULL,
    CONSTRAINT ck_exec_configs_owner_shape CHECK (((principal_id IS NULL) <> (project_id IS NULL)))
);


--
-- Name: exec_configs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.exec_configs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: exec_configs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.exec_configs_id_seq OWNED BY public.exec_configs.id;


--
-- Name: execution_event_evidence; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.execution_event_evidence (
    execution_id bigint NOT NULL,
    seq integer NOT NULL,
    evidence jsonb NOT NULL
);


--
-- Name: execution_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.execution_events (
    id bigint NOT NULL,
    execution_id bigint NOT NULL,
    seq integer NOT NULL,
    ts timestamp with time zone NOT NULL,
    kind character varying(8) NOT NULL,
    level character varying(16),
    category character varying(24),
    module character varying(128),
    service character varying(128),
    protocol character varying(64),
    unit character varying(255),
    attempt character varying(16),
    step character varying(64),
    event_type character varying(64),
    message text,
    payload jsonb NOT NULL,
    endpoint character varying(128)
);


--
-- Name: execution_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.execution_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: execution_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.execution_events_id_seq OWNED BY public.execution_events.id;


--
-- Name: execution_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.execution_jobs (
    id bigint NOT NULL,
    execution_id bigint NOT NULL,
    status character varying(16) DEFAULT 'queued'::character varying NOT NULL,
    kind character varying(16) DEFAULT 'cases'::character varying NOT NULL,
    payload jsonb NOT NULL,
    claimed_by character varying(64),
    claimed_at timestamp with time zone,
    heartbeat_at timestamp with time zone,
    attempts integer DEFAULT 0 NOT NULL,
    cancel_requested boolean DEFAULT false NOT NULL,
    last_error text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: execution_jobs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.execution_jobs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: execution_jobs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.execution_jobs_id_seq OWNED BY public.execution_jobs.id;


--
-- Name: execution_rows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.execution_rows (
    id bigint NOT NULL,
    execution_id bigint NOT NULL,
    seq integer NOT NULL,
    dataset_id character varying(128),
    injection_id character varying(128),
    row_index integer NOT NULL,
    rep integer NOT NULL,
    status character varying(24) NOT NULL,
    case_dir character varying(255) NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    unit_id character varying(255) DEFAULT ''::character varying NOT NULL,
    branch character varying(16) DEFAULT 'main'::character varying NOT NULL,
    attempts integer DEFAULT 1 NOT NULL,
    server_slot integer,
    run_error text
);


--
-- Name: execution_rows_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.execution_rows_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: execution_rows_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.execution_rows_id_seq OWNED BY public.execution_rows.id;


--
-- Name: execution_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.execution_snapshots (
    execution_id bigint NOT NULL,
    source_snapshot jsonb NOT NULL,
    execution_context_snapshot jsonb
);


--
-- Name: execution_steps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.execution_steps (
    id bigint NOT NULL,
    execution_id bigint NOT NULL,
    row_seq integer DEFAULT '-1'::integer NOT NULL,
    unit character varying(255) DEFAULT ''::character varying NOT NULL,
    attempt character varying(16) DEFAULT ''::character varying NOT NULL,
    step_id character varying(64) NOT NULL,
    event_seq integer DEFAULT 0 NOT NULL,
    step_name character varying(255) DEFAULT ''::character varying NOT NULL,
    description text,
    call_summary character varying(1024) DEFAULT ''::character varying NOT NULL,
    status character varying(16) NOT NULL,
    duration_ms double precision DEFAULT '0'::double precision NOT NULL,
    error text,
    assertion_count integer DEFAULT 0 NOT NULL,
    assertion_passed integer DEFAULT 0 NOT NULL,
    assertions jsonb DEFAULT '[]'::jsonb NOT NULL,
    extracts jsonb DEFAULT '[]'::jsonb NOT NULL,
    failure_evidence jsonb,
    ended_at timestamp with time zone
);


--
-- Name: execution_steps_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.execution_steps_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: execution_steps_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.execution_steps_id_seq OWNED BY public.execution_steps.id;


--
-- Name: executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.executions (
    id bigint NOT NULL,
    scenario_id character varying(128),
    scenario_name character varying(255) NOT NULL,
    owner_id integer,
    owner_name character varying(128) NOT NULL,
    status character varying(16) NOT NULL,
    batch_id character varying(64),
    total_runs integer NOT NULL,
    passed integer NOT NULL,
    failed integer NOT NULL,
    config_json jsonb NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    skipped integer DEFAULT 0 NOT NULL,
    source_type character varying(32) DEFAULT 'scenario'::character varying NOT NULL,
    suite_id integer,
    plate_pins jsonb,
    m2_hash character varying(64),
    baseline_eligible boolean DEFAULT false NOT NULL,
    baseline_block character varying(16),
    baseline_evidence jsonb,
    client_ref character varying(128),
    callback_path_override character varying(256),
    token_id bigint,
    project_id_snapshot integer,
    source_id character varying(128) NOT NULL,
    source_revision character varying(128),
    principal_id_snapshot bigint NOT NULL,
    project_uid_snapshot uuid,
    subscription_id bigint,
    template_id integer,
    template_revision bigint,
    exec_config_id bigint,
    exec_config_revision bigint,
    dispatch_state character varying(16) DEFAULT 'pending'::character varying NOT NULL,
    launch_id character varying(64),
    executor_instance_id bigint,
    executor_instance_epoch bigint,
    executor_run_id character varying(64),
    accepted_at timestamp with time zone,
    dispatch_reason character varying(32),
    CONSTRAINT ck_execution_accepted CHECK ((((executor_run_id IS NULL) = (accepted_at IS NULL)) AND (((dispatch_state)::text <> 'accepted'::text) OR (executor_run_id IS NOT NULL)) AND ((executor_run_id IS NULL) OR ((dispatch_state)::text = ANY ((ARRAY['accepted'::character varying, 'unknown'::character varying])::text[]))))),
    CONSTRAINT ck_execution_dispatch_reason CHECK ((((dispatch_reason IS NULL) OR ((dispatch_reason)::text = ANY ((ARRAY['response_lost'::character varying, 'reconcile_unavailable'::character varying, 'unknown_outcome'::character varying])::text[]))) AND (((dispatch_state)::text = 'unknown'::text) = (dispatch_reason IS NOT NULL)))),
    CONSTRAINT ck_execution_dispatch_state CHECK ((((dispatch_state)::text = ANY ((ARRAY['pending'::character varying, 'accepted'::character varying, 'unknown'::character varying])::text[])) AND ((launch_id IS NULL) = (executor_instance_id IS NULL)) AND ((launch_id IS NULL) = (executor_instance_epoch IS NULL)) AND (((dispatch_state)::text = 'pending'::text) OR (launch_id IS NOT NULL)) AND (((status)::text = ANY ((ARRAY['queued'::character varying, 'running'::character varying])::text[])) OR ((dispatch_state)::text <> 'unknown'::text)))),
    CONSTRAINT ck_execution_integration_columns CHECK (((((source_type)::text = 'integration_subscription'::text) AND (subscription_id IS NOT NULL) AND (template_id IS NOT NULL)) OR (((source_type)::text <> 'integration_subscription'::text) AND (subscription_id IS NULL) AND (template_id IS NULL) AND (template_revision IS NULL) AND (exec_config_id IS NULL) AND (exec_config_revision IS NULL) AND (launch_id IS NULL) AND (executor_instance_id IS NULL) AND (executor_instance_epoch IS NULL) AND (executor_run_id IS NULL) AND (accepted_at IS NULL) AND (dispatch_reason IS NULL) AND ((dispatch_state)::text = 'pending'::text)))),
    CONSTRAINT ck_execution_project_snapshot CHECK ((((project_id_snapshot IS NULL) = (project_uid_snapshot IS NULL)) AND (((source_type)::text = 'ad_hoc'::text) = (project_id_snapshot IS NULL)))),
    CONSTRAINT ck_execution_signing_status CHECK (((launch_id IS NULL) OR (((status)::text IS DISTINCT FROM 'queued'::text) AND (((source_type)::text = 'ad_hoc'::text) OR (source_revision IS NOT NULL))))),
    CONSTRAINT ck_execution_source CHECK ((((source_type)::text = ANY ((ARRAY['scenario'::character varying, 'suite'::character varying, 'integration_subscription'::character varying, 'ad_hoc'::character varying])::text[])) AND (((source_type)::text = 'scenario'::text) = (scenario_id IS NOT NULL)) AND (((source_type)::text <> 'scenario'::text) OR ((scenario_id)::text = (source_id)::text)))),
    CONSTRAINT ck_execution_source_revision CHECK ((((source_type)::text = 'ad_hoc'::text) OR ((status)::text = ANY ((ARRAY['queued'::character varying, 'failed'::character varying, 'canceled'::character varying])::text[])) OR (source_revision IS NOT NULL)))
);


--
-- Name: executions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.executions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.executions_id_seq OWNED BY public.executions.id;


--
-- Name: executor_instances; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.executor_instances (
    id bigint NOT NULL,
    instance_id character varying(64) NOT NULL,
    endpoint character varying(512) NOT NULL,
    auth_secret_enc text NOT NULL,
    platform_process character varying(128) NOT NULL,
    pid integer NOT NULL,
    pid_started_at timestamp with time zone NOT NULL,
    epoch bigint DEFAULT 0 NOT NULL,
    issued_count bigint DEFAULT 0 NOT NULL,
    heartbeat_at timestamp with time zone,
    lease_expires_at timestamp with time zone,
    status character varying(16) DEFAULT 'active'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_executor_instance_status CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'retired'::character varying])::text[])))
);


--
-- Name: executor_instances_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.executor_instances_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: executor_instances_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.executor_instances_id_seq OWNED BY public.executor_instances.id;


--
-- Name: identity_project_grants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.identity_project_grants (
    id integer NOT NULL,
    identity_id integer NOT NULL,
    project_id integer NOT NULL,
    source_promotion_id integer,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: identity_project_grants_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.identity_project_grants_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: identity_project_grants_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.identity_project_grants_id_seq OWNED BY public.identity_project_grants.id;


--
-- Name: integration_cancellation_outbox; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.integration_cancellation_outbox (
    id bigint NOT NULL,
    execution_id bigint NOT NULL,
    cancel_source character varying(16) NOT NULL,
    request_snapshot jsonb NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    next_attempt_at timestamp with time zone,
    status character varying(16) DEFAULT 'pending'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_cancellation_outbox_source CHECK (((cancel_source)::text = ANY ((ARRAY['user'::character varying, 'timeout'::character varying, 'revocation'::character varying])::text[]))),
    CONSTRAINT ck_cancellation_outbox_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'delivered'::character varying, 'unreachable'::character varying])::text[])))
);


--
-- Name: integration_cancellation_outbox_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.integration_cancellation_outbox_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: integration_cancellation_outbox_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.integration_cancellation_outbox_id_seq OWNED BY public.integration_cancellation_outbox.id;


--
-- Name: integration_subscriptions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.integration_subscriptions (
    id integer NOT NULL,
    template_id integer NOT NULL,
    holder_id integer NOT NULL,
    trigger_cron character varying(64) NOT NULL,
    result_policy character varying(16) NOT NULL,
    target_system character varying(64) NOT NULL,
    output_mapping jsonb NOT NULL,
    state_mapping jsonb NOT NULL,
    credential_source character varying(16),
    scheme_choice character varying(16) NOT NULL,
    scheme_id character varying(128),
    scheme_uid character varying(64),
    consent_fingerprint character varying(64) NOT NULL,
    consented_at timestamp with time zone,
    enabled boolean NOT NULL,
    next_run_at timestamp with time zone,
    state character varying(16) NOT NULL,
    paused_reason character varying(32) NOT NULL,
    running_since timestamp with time zone,
    last_run_at timestamp with time zone,
    last_error text NOT NULL,
    last_outputs jsonb NOT NULL,
    state_vars jsonb NOT NULL,
    last_manual_run_at timestamp with time zone,
    fail_streak integer NOT NULL,
    run_status character varying(16) NOT NULL,
    check_status character varying(16) NOT NULL,
    check_message text NOT NULL,
    check_changed_at timestamp with time zone,
    check_notified_status character varying(16) NOT NULL,
    check_notified_at timestamp with time zone,
    resume_requested boolean DEFAULT false NOT NULL,
    reconfirmed_pending boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    exec_config_id integer,
    exec_config_revision bigint DEFAULT 0 NOT NULL
);


--
-- Name: integration_subscriptions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.integration_subscriptions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: integration_subscriptions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.integration_subscriptions_id_seq OWNED BY public.integration_subscriptions.id;


--
-- Name: integration_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.integration_tasks (
    id integer NOT NULL,
    name character varying(128) NOT NULL,
    owner_id integer NOT NULL,
    target_type character varying(16) DEFAULT 'scenario'::character varying NOT NULL,
    scenario_id character varying(128),
    suite_id integer,
    scheme_id character varying(128),
    target_system character varying(64) DEFAULT ''::character varying NOT NULL,
    trigger_cron character varying(64) DEFAULT '*/5 * * * *'::character varying NOT NULL,
    result_policy character varying(16) DEFAULT 'latest'::character varying NOT NULL,
    card_template character varying(16) DEFAULT 'status'::character varying NOT NULL,
    output_mapping jsonb DEFAULT '{}'::json NOT NULL,
    state_mapping jsonb DEFAULT '{}'::json NOT NULL,
    updated_by integer,
    removed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    client_ref character varying(128),
    callback_path_override character varying(256),
    token_id bigint,
    project_id integer,
    is_platform_template boolean DEFAULT false NOT NULL,
    revision bigint DEFAULT 0 NOT NULL,
    source_template_id integer,
    source_template_version bigint
);


--
-- Name: integration_tasks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.integration_tasks_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: integration_tasks_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.integration_tasks_id_seq OWNED BY public.integration_tasks.id;


--
-- Name: notifications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notifications (
    id bigint NOT NULL,
    user_id integer NOT NULL,
    type character varying(32) NOT NULL,
    title character varying(255) NOT NULL,
    body text NOT NULL,
    link character varying(255),
    batch_id character varying(64),
    expires_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    read_at timestamp with time zone,
    resource_type character varying(32),
    resource_id character varying(128),
    payload jsonb
);


--
-- Name: notifications_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.notifications_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notifications_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.notifications_id_seq OWNED BY public.notifications.id;


--
-- Name: project_bindings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.project_bindings (
    id bigint NOT NULL,
    project_id integer NOT NULL,
    category character varying(16) NOT NULL,
    name character varying(128) NOT NULL,
    detail character varying(255),
    url character varying(512) NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_project_bindings_category CHECK (((category)::text = ANY ((ARRAY['service'::character varying, 'document'::character varying, 'link'::character varying])::text[]))),
    CONSTRAINT ck_project_bindings_url_scheme CHECK ((((url)::text ~~ 'http://%'::text) OR ((url)::text ~~ 'https://%'::text)))
);


--
-- Name: project_bindings_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.project_bindings_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: project_bindings_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.project_bindings_id_seq OWNED BY public.project_bindings.id;


--
-- Name: project_disposal_steps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.project_disposal_steps (
    id integer NOT NULL,
    project_id integer NOT NULL,
    initiated_by integer,
    step character varying(16) NOT NULL,
    status character varying(16) NOT NULL,
    attempts integer NOT NULL,
    next_retry_at timestamp with time zone,
    objects jsonb NOT NULL,
    last_error text NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_project_disposal_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'done'::character varying, 'failed'::character varying])::text[]))),
    CONSTRAINT ck_project_disposal_step CHECK (((step)::text = ANY ((ARRAY['quiesce'::character varying, 'dispose'::character varying, 'verify'::character varying])::text[])))
);


--
-- Name: project_disposal_steps_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.project_disposal_steps_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: project_disposal_steps_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.project_disposal_steps_id_seq OWNED BY public.project_disposal_steps.id;


--
-- Name: project_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.project_members (
    project_id integer NOT NULL,
    user_id integer NOT NULL,
    role character varying(16) DEFAULT 'member'::character varying NOT NULL,
    added_by integer,
    added_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: project_promotions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.project_promotions (
    id integer NOT NULL,
    project_id integer NOT NULL,
    kind character varying(16) NOT NULL,
    source_id character varying(128) NOT NULL,
    applicant_id integer NOT NULL,
    status character varying(16) DEFAULT 'pending'::character varying NOT NULL,
    conflicts jsonb NOT NULL,
    resolution jsonb,
    note text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: project_promotions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.project_promotions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: project_promotions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.project_promotions_id_seq OWNED BY public.project_promotions.id;


--
-- Name: projects; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.projects (
    id integer NOT NULL,
    name character varying(128) NOT NULL,
    kind character varying(16) DEFAULT 'normal'::character varying NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    created_by integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    default_environment_id integer,
    project_uid uuid DEFAULT gen_random_uuid() NOT NULL,
    owner_id integer,
    is_default boolean DEFAULT false NOT NULL,
    status character varying(16) DEFAULT 'active'::character varying NOT NULL,
    CONSTRAINT ck_projects_default_private CHECK (((NOT is_default) OR ((kind)::text = 'private'::text))),
    CONSTRAINT ck_projects_kind CHECK (((kind)::text = ANY ((ARRAY['private'::character varying, 'public'::character varying, 'normal'::character varying])::text[]))),
    CONSTRAINT ck_projects_owner_shape CHECK (((((kind)::text = 'private'::text) AND (owner_id IS NOT NULL)) OR (((kind)::text <> 'private'::text) AND (owner_id IS NULL)))),
    CONSTRAINT ck_projects_status CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'archived'::character varying, 'deleting'::character varying, 'delete_failed'::character varying])::text[])))
);


--
-- Name: projects_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.projects_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: projects_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.projects_id_seq OWNED BY public.projects.id;


--
-- Name: recent_visits; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.recent_visits (
    id bigint NOT NULL,
    principal_id integer NOT NULL,
    kind character varying(32) NOT NULL,
    object_id character varying(64) NOT NULL,
    project_id integer,
    visited_at timestamp with time zone DEFAULT now() NOT NULL,
    visit_count integer DEFAULT 1 NOT NULL,
    CONSTRAINT ck_recent_visits_kind CHECK (((kind)::text = ANY ((ARRAY['scenario'::character varying, 'suite'::character varying, 'project'::character varying, 'execution'::character varying, 'integration_task'::character varying])::text[])))
);


--
-- Name: recent_visits_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.recent_visits_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: recent_visits_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.recent_visits_id_seq OWNED BY public.recent_visits.id;


--
-- Name: report_definitions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.report_definitions (
    id integer NOT NULL,
    name character varying(128) NOT NULL,
    description text NOT NULL,
    definition jsonb NOT NULL,
    owner_id integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    project_id integer NOT NULL
);


--
-- Name: report_definitions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.report_definitions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: report_definitions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.report_definitions_id_seq OWNED BY public.report_definitions.id;


--
-- Name: scenario_asset_imports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scenario_asset_imports (
    id integer NOT NULL,
    project_id integer NOT NULL,
    package_id character varying(128) NOT NULL,
    source_scenario_id character varying(128) NOT NULL,
    request_digest character varying(64) NOT NULL,
    restored_scenario_id character varying(128) NOT NULL,
    restored_scheme_ids jsonb NOT NULL,
    default_scheme_id character varying(128),
    report jsonb NOT NULL,
    notes text,
    created_by integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: scenario_asset_imports_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.scenario_asset_imports_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: scenario_asset_imports_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.scenario_asset_imports_id_seq OWNED BY public.scenario_asset_imports.id;


--
-- Name: scenario_endpoint_refs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scenario_endpoint_refs (
    scenario_id character varying(128) NOT NULL,
    step_index integer NOT NULL,
    source character varying(16) NOT NULL,
    field_name character varying(255) NOT NULL,
    endpoint_id character varying(255) NOT NULL,
    via_var text,
    via_vars jsonb
);


--
-- Name: scheme_repair_diagnosis; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheme_repair_diagnosis (
    scheme_id character varying(128) NOT NULL,
    source_combo_ref text,
    resolved_combo_id integer,
    resolved_project_id integer,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: scheme_repair_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheme_repair_events (
    id integer NOT NULL,
    scheme_id character varying(128) NOT NULL,
    scheme_uid uuid NOT NULL,
    project_id integer NOT NULL,
    action character varying(32) NOT NULL,
    old_status character varying(16),
    new_status character varying(16),
    old_reason character varying(32),
    new_reason character varying(32),
    old_combo_id integer,
    new_combo_id integer,
    old_revision integer,
    new_revision integer,
    source_combo_ref text,
    resolved_combo_id integer,
    resolved_project_id integer,
    reason text,
    request_id character varying(128),
    actor_id integer,
    actor_name character varying(128) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: scheme_repair_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.scheme_repair_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: scheme_repair_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.scheme_repair_events_id_seq OWNED BY public.scheme_repair_events.id;


--
-- Name: service_identities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_identities (
    id integer NOT NULL,
    alias_name character varying(128) NOT NULL,
    base_service character varying(128) NOT NULL,
    env_id integer NOT NULL,
    ref_mode character varying(16) DEFAULT 'default'::character varying NOT NULL,
    ref_username character varying(128) DEFAULT ''::character varying NOT NULL,
    display character varying(128) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: service_identities_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.service_identities_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: service_identities_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.service_identities_id_seq OWNED BY public.service_identities.id;


--
-- Name: services; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.services (
    id integer NOT NULL,
    name character varying(128) NOT NULL,
    system character varying(128) DEFAULT ''::character varying NOT NULL,
    kind character varying(16) DEFAULT 'plate'::character varying NOT NULL,
    abbr character varying(64) DEFAULT ''::character varying NOT NULL,
    description character varying(1024) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: services_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.services_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: services_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.services_id_seq OWNED BY public.services.id;


--
-- Name: suite_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.suite_members (
    suite_id integer NOT NULL,
    scenario_id character varying(128) NOT NULL,
    sort integer DEFAULT 0 NOT NULL,
    added_at timestamp with time zone DEFAULT now() NOT NULL,
    role character varying(16) DEFAULT 'main'::character varying NOT NULL,
    project_id integer NOT NULL
);


--
-- Name: suites; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.suites (
    id integer NOT NULL,
    name character varying(128) NOT NULL,
    description character varying(512) DEFAULT ''::character varying NOT NULL,
    owner_id integer NOT NULL,
    mode character varying(32) DEFAULT 'aggregate'::character varying NOT NULL,
    mode_config jsonb NOT NULL,
    forked_from_id integer,
    forked_from_owner_name character varying(128),
    forked_from_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    rev integer DEFAULT 0 NOT NULL,
    project_id integer NOT NULL
);


--
-- Name: suites_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.suites_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: suites_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.suites_id_seq OWNED BY public.suites.id;


--
-- Name: system_env_instances; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.system_env_instances (
    id integer NOT NULL,
    system character varying(128) NOT NULL,
    env_id integer NOT NULL,
    login_url character varying(512) DEFAULT ''::character varying NOT NULL,
    line character varying(64) DEFAULT ''::character varying NOT NULL,
    note character varying(256) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    group_id character varying(36) NOT NULL
);


--
-- Name: system_env_instances_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.system_env_instances_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: system_env_instances_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.system_env_instances_id_seq OWNED BY public.system_env_instances.id;


--
-- Name: user_prefs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_prefs (
    user_id integer NOT NULL,
    key character varying(64) NOT NULL,
    value jsonb NOT NULL
);


--
-- Name: user_stars; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_stars (
    user_id integer NOT NULL,
    scenario_id character varying(128) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id integer NOT NULL,
    username character varying(64) NOT NULL,
    display_name character varying(128) NOT NULL,
    password_hash text NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    role character varying(16) DEFAULT 'member'::character varying NOT NULL,
    is_system boolean DEFAULT false NOT NULL,
    token_version integer DEFAULT 0 NOT NULL,
    must_change_password boolean DEFAULT false NOT NULL
);


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: webhook_deliveries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.webhook_deliveries (
    id bigint NOT NULL,
    event_type character varying(64) NOT NULL,
    execution_id bigint,
    url character varying(768) NOT NULL,
    body text NOT NULL,
    status character varying(16) DEFAULT 'pending'::character varying NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    last_error text,
    next_retry_at timestamp with time zone,
    delivered_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    token_id bigint,
    token_name character varying(64) DEFAULT ''::character varying NOT NULL,
    subscription_id integer
);


--
-- Name: webhook_deliveries_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.webhook_deliveries_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: webhook_deliveries_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.webhook_deliveries_id_seq OWNED BY public.webhook_deliveries.id;


--
-- Name: access_token_scopes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_token_scopes ALTER COLUMN id SET DEFAULT nextval('public.access_token_scopes_id_seq'::regclass);


--
-- Name: access_tokens id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_tokens ALTER COLUMN id SET DEFAULT nextval('public.access_tokens_id_seq'::regclass);


--
-- Name: account_combos id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account_combos ALTER COLUMN id SET DEFAULT nextval('public.account_combos_id_seq'::regclass);


--
-- Name: activity_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_events ALTER COLUMN id SET DEFAULT nextval('public.activity_events_id_seq'::regclass);


--
-- Name: adaptation_ops id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adaptation_ops ALTER COLUMN id SET DEFAULT nextval('public.adaptation_ops_id_seq'::regclass);


--
-- Name: adaptation_snapshots id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adaptation_snapshots ALTER COLUMN id SET DEFAULT nextval('public.adaptation_snapshots_id_seq'::regclass);


--
-- Name: audit_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs ALTER COLUMN id SET DEFAULT nextval('public.audit_logs_id_seq'::regclass);


--
-- Name: auth_accounts id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_accounts ALTER COLUMN id SET DEFAULT nextval('public.auth_accounts_id_seq'::regclass);


--
-- Name: board_cards id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.board_cards ALTER COLUMN id SET DEFAULT nextval('public.board_cards_id_seq'::regclass);


--
-- Name: carry_global_defaults id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carry_global_defaults ALTER COLUMN id SET DEFAULT nextval('public.carry_global_defaults_id_seq'::regclass);


--
-- Name: carry_service_bindings id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carry_service_bindings ALTER COLUMN id SET DEFAULT nextval('public.carry_service_bindings_id_seq'::regclass);


--
-- Name: composer_data_sets id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_data_sets ALTER COLUMN id SET DEFAULT nextval('public.composer_data_sets_id_seq'::regclass);


--
-- Name: composer_run_schemes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_run_schemes ALTER COLUMN id SET DEFAULT nextval('public.composer_run_schemes_id_seq'::regclass);


--
-- Name: composer_scenarios id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_scenarios ALTER COLUMN id SET DEFAULT nextval('public.composer_scenarios_id_seq'::regclass);


--
-- Name: constant_entries id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.constant_entries ALTER COLUMN id SET DEFAULT nextval('public.constant_entries_id_seq'::regclass);


--
-- Name: deployments id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.deployments ALTER COLUMN id SET DEFAULT nextval('public.deployments_id_seq'::regclass);


--
-- Name: environments id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environments ALTER COLUMN id SET DEFAULT nextval('public.environments_id_seq'::regclass);


--
-- Name: exec_configs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exec_configs ALTER COLUMN id SET DEFAULT nextval('public.exec_configs_id_seq'::regclass);


--
-- Name: execution_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_events ALTER COLUMN id SET DEFAULT nextval('public.execution_events_id_seq'::regclass);


--
-- Name: execution_jobs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_jobs ALTER COLUMN id SET DEFAULT nextval('public.execution_jobs_id_seq'::regclass);


--
-- Name: execution_rows id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_rows ALTER COLUMN id SET DEFAULT nextval('public.execution_rows_id_seq'::regclass);


--
-- Name: execution_steps id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_steps ALTER COLUMN id SET DEFAULT nextval('public.execution_steps_id_seq'::regclass);


--
-- Name: executions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.executions ALTER COLUMN id SET DEFAULT nextval('public.executions_id_seq'::regclass);


--
-- Name: executor_instances id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.executor_instances ALTER COLUMN id SET DEFAULT nextval('public.executor_instances_id_seq'::regclass);


--
-- Name: identity_project_grants id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.identity_project_grants ALTER COLUMN id SET DEFAULT nextval('public.identity_project_grants_id_seq'::regclass);


--
-- Name: integration_cancellation_outbox id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_cancellation_outbox ALTER COLUMN id SET DEFAULT nextval('public.integration_cancellation_outbox_id_seq'::regclass);


--
-- Name: integration_subscriptions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_subscriptions ALTER COLUMN id SET DEFAULT nextval('public.integration_subscriptions_id_seq'::regclass);


--
-- Name: integration_tasks id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_tasks ALTER COLUMN id SET DEFAULT nextval('public.integration_tasks_id_seq'::regclass);


--
-- Name: notifications id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications ALTER COLUMN id SET DEFAULT nextval('public.notifications_id_seq'::regclass);


--
-- Name: project_bindings id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_bindings ALTER COLUMN id SET DEFAULT nextval('public.project_bindings_id_seq'::regclass);


--
-- Name: project_disposal_steps id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_disposal_steps ALTER COLUMN id SET DEFAULT nextval('public.project_disposal_steps_id_seq'::regclass);


--
-- Name: project_promotions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_promotions ALTER COLUMN id SET DEFAULT nextval('public.project_promotions_id_seq'::regclass);


--
-- Name: projects id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.projects ALTER COLUMN id SET DEFAULT nextval('public.projects_id_seq'::regclass);


--
-- Name: recent_visits id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recent_visits ALTER COLUMN id SET DEFAULT nextval('public.recent_visits_id_seq'::regclass);


--
-- Name: report_definitions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_definitions ALTER COLUMN id SET DEFAULT nextval('public.report_definitions_id_seq'::regclass);


--
-- Name: scenario_asset_imports id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scenario_asset_imports ALTER COLUMN id SET DEFAULT nextval('public.scenario_asset_imports_id_seq'::regclass);


--
-- Name: scheme_repair_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheme_repair_events ALTER COLUMN id SET DEFAULT nextval('public.scheme_repair_events_id_seq'::regclass);


--
-- Name: service_identities id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_identities ALTER COLUMN id SET DEFAULT nextval('public.service_identities_id_seq'::regclass);


--
-- Name: services id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.services ALTER COLUMN id SET DEFAULT nextval('public.services_id_seq'::regclass);


--
-- Name: suites id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.suites ALTER COLUMN id SET DEFAULT nextval('public.suites_id_seq'::regclass);


--
-- Name: system_env_instances id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_env_instances ALTER COLUMN id SET DEFAULT nextval('public.system_env_instances_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Name: webhook_deliveries id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries ALTER COLUMN id SET DEFAULT nextval('public.webhook_deliveries_id_seq'::regclass);


--
-- Name: access_token_scopes access_token_scopes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_token_scopes
    ADD CONSTRAINT access_token_scopes_pkey PRIMARY KEY (id);


--
-- Name: access_tokens access_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_tokens
    ADD CONSTRAINT access_tokens_pkey PRIMARY KEY (id);


--
-- Name: access_tokens access_tokens_token_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_tokens
    ADD CONSTRAINT access_tokens_token_hash_key UNIQUE (token_hash);


--
-- Name: account_combos account_combos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account_combos
    ADD CONSTRAINT account_combos_pkey PRIMARY KEY (id);


--
-- Name: activity_events activity_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_events
    ADD CONSTRAINT activity_events_pkey PRIMARY KEY (id);


--
-- Name: adaptation_batches adaptation_batches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adaptation_batches
    ADD CONSTRAINT adaptation_batches_pkey PRIMARY KEY (batch_id);


--
-- Name: adaptation_ops adaptation_ops_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adaptation_ops
    ADD CONSTRAINT adaptation_ops_pkey PRIMARY KEY (id);


--
-- Name: adaptation_snapshots adaptation_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adaptation_snapshots
    ADD CONSTRAINT adaptation_snapshots_pkey PRIMARY KEY (id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: audit_logs audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_pkey PRIMARY KEY (id);


--
-- Name: auth_accounts auth_accounts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_accounts
    ADD CONSTRAINT auth_accounts_pkey PRIMARY KEY (id);


--
-- Name: board_cards board_cards_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.board_cards
    ADD CONSTRAINT board_cards_pkey PRIMARY KEY (id);


--
-- Name: carry_global_defaults carry_global_defaults_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carry_global_defaults
    ADD CONSTRAINT carry_global_defaults_pkey PRIMARY KEY (id);


--
-- Name: carry_service_bindings carry_service_bindings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carry_service_bindings
    ADD CONSTRAINT carry_service_bindings_pkey PRIMARY KEY (id);


--
-- Name: composer_data_sets composer_data_sets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_data_sets
    ADD CONSTRAINT composer_data_sets_pkey PRIMARY KEY (id);


--
-- Name: composer_run_schemes composer_run_schemes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_run_schemes
    ADD CONSTRAINT composer_run_schemes_pkey PRIMARY KEY (id);


--
-- Name: composer_run_schemes composer_run_schemes_scheme_uid_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_run_schemes
    ADD CONSTRAINT composer_run_schemes_scheme_uid_key UNIQUE (scheme_uid);


--
-- Name: composer_scenarios composer_scenarios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_scenarios
    ADD CONSTRAINT composer_scenarios_pkey PRIMARY KEY (id);


--
-- Name: constant_entries constant_entries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.constant_entries
    ADD CONSTRAINT constant_entries_pkey PRIMARY KEY (id);


--
-- Name: deployments deployments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.deployments
    ADD CONSTRAINT deployments_pkey PRIMARY KEY (id);


--
-- Name: environments environments_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environments
    ADD CONSTRAINT environments_name_key UNIQUE (name);


--
-- Name: environments environments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environments
    ADD CONSTRAINT environments_pkey PRIMARY KEY (id);


--
-- Name: exec_configs exec_configs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exec_configs
    ADD CONSTRAINT exec_configs_pkey PRIMARY KEY (id);


--
-- Name: execution_event_evidence execution_event_evidence_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_event_evidence
    ADD CONSTRAINT execution_event_evidence_pkey PRIMARY KEY (execution_id, seq);


--
-- Name: execution_events execution_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_events
    ADD CONSTRAINT execution_events_pkey PRIMARY KEY (id);


--
-- Name: execution_jobs execution_jobs_execution_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_jobs
    ADD CONSTRAINT execution_jobs_execution_id_key UNIQUE (execution_id);


--
-- Name: execution_jobs execution_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_jobs
    ADD CONSTRAINT execution_jobs_pkey PRIMARY KEY (id);


--
-- Name: execution_rows execution_rows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_rows
    ADD CONSTRAINT execution_rows_pkey PRIMARY KEY (id);


--
-- Name: execution_snapshots execution_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_snapshots
    ADD CONSTRAINT execution_snapshots_pkey PRIMARY KEY (execution_id);


--
-- Name: execution_steps execution_steps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_steps
    ADD CONSTRAINT execution_steps_pkey PRIMARY KEY (id);


--
-- Name: executions executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.executions
    ADD CONSTRAINT executions_pkey PRIMARY KEY (id);


--
-- Name: executor_instances executor_instances_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.executor_instances
    ADD CONSTRAINT executor_instances_pkey PRIMARY KEY (id);


--
-- Name: identity_project_grants identity_project_grants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.identity_project_grants
    ADD CONSTRAINT identity_project_grants_pkey PRIMARY KEY (id);


--
-- Name: integration_cancellation_outbox integration_cancellation_outbox_execution_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_cancellation_outbox
    ADD CONSTRAINT integration_cancellation_outbox_execution_id_key UNIQUE (execution_id);


--
-- Name: integration_cancellation_outbox integration_cancellation_outbox_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_cancellation_outbox
    ADD CONSTRAINT integration_cancellation_outbox_pkey PRIMARY KEY (id);


--
-- Name: integration_subscriptions integration_subscriptions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_subscriptions
    ADD CONSTRAINT integration_subscriptions_pkey PRIMARY KEY (id);


--
-- Name: integration_tasks integration_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_tasks
    ADD CONSTRAINT integration_tasks_pkey PRIMARY KEY (id);


--
-- Name: notifications notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (id);


--
-- Name: project_bindings project_bindings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_bindings
    ADD CONSTRAINT project_bindings_pkey PRIMARY KEY (id);


--
-- Name: project_disposal_steps project_disposal_steps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_disposal_steps
    ADD CONSTRAINT project_disposal_steps_pkey PRIMARY KEY (id);


--
-- Name: project_members project_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT project_members_pkey PRIMARY KEY (project_id, user_id);


--
-- Name: project_promotions project_promotions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_promotions
    ADD CONSTRAINT project_promotions_pkey PRIMARY KEY (id);


--
-- Name: projects projects_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_pkey PRIMARY KEY (id);


--
-- Name: projects projects_project_uid_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_project_uid_key UNIQUE (project_uid);


--
-- Name: recent_visits recent_visits_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recent_visits
    ADD CONSTRAINT recent_visits_pkey PRIMARY KEY (id);


--
-- Name: report_definitions report_definitions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_definitions
    ADD CONSTRAINT report_definitions_pkey PRIMARY KEY (id);


--
-- Name: scenario_asset_imports scenario_asset_imports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scenario_asset_imports
    ADD CONSTRAINT scenario_asset_imports_pkey PRIMARY KEY (id);


--
-- Name: scenario_endpoint_refs scenario_endpoint_refs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scenario_endpoint_refs
    ADD CONSTRAINT scenario_endpoint_refs_pkey PRIMARY KEY (scenario_id, step_index, source, field_name);


--
-- Name: scheme_repair_diagnosis scheme_repair_diagnosis_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheme_repair_diagnosis
    ADD CONSTRAINT scheme_repair_diagnosis_pkey PRIMARY KEY (scheme_id);


--
-- Name: scheme_repair_events scheme_repair_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheme_repair_events
    ADD CONSTRAINT scheme_repair_events_pkey PRIMARY KEY (id);


--
-- Name: service_identities service_identities_alias_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_identities
    ADD CONSTRAINT service_identities_alias_name_key UNIQUE (alias_name);


--
-- Name: service_identities service_identities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_identities
    ADD CONSTRAINT service_identities_pkey PRIMARY KEY (id);


--
-- Name: services services_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.services
    ADD CONSTRAINT services_name_key UNIQUE (name);


--
-- Name: services services_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.services
    ADD CONSTRAINT services_pkey PRIMARY KEY (id);


--
-- Name: suite_members suite_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.suite_members
    ADD CONSTRAINT suite_members_pkey PRIMARY KEY (suite_id, scenario_id);


--
-- Name: suites suites_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.suites
    ADD CONSTRAINT suites_pkey PRIMARY KEY (id);


--
-- Name: system_env_instances system_env_instances_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_env_instances
    ADD CONSTRAINT system_env_instances_pkey PRIMARY KEY (id);


--
-- Name: account_combos uq_account_combos_project_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account_combos
    ADD CONSTRAINT uq_account_combos_project_name UNIQUE (project_id, name);


--
-- Name: auth_accounts uq_account_pool_system_env_user; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_accounts
    ADD CONSTRAINT uq_account_pool_system_env_user UNIQUE NULLS NOT DISTINCT (owner_id, project_id, system, env_id, username);


--
-- Name: carry_global_defaults uq_carry_default_path; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carry_global_defaults
    ADD CONSTRAINT uq_carry_default_path UNIQUE (scope, scope_id, field_path);


--
-- Name: carry_service_bindings uq_carry_svc_path; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carry_service_bindings
    ADD CONSTRAINT uq_carry_svc_path UNIQUE (scope, scope_id, config_key, field_path, instance_env_id);


--
-- Name: constant_entries uq_constant_owner_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.constant_entries
    ADD CONSTRAINT uq_constant_owner_name UNIQUE (owner_id, name);


--
-- Name: deployments uq_deployments_service_env; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.deployments
    ADD CONSTRAINT uq_deployments_service_env UNIQUE (base_service, env_id);


--
-- Name: identity_project_grants uq_identity_grant_identity_project; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.identity_project_grants
    ADD CONSTRAINT uq_identity_grant_identity_project UNIQUE (identity_id, project_id);


--
-- Name: system_env_instances uq_instance_system_env; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_env_instances
    ADD CONSTRAINT uq_instance_system_env UNIQUE (system, env_id);


--
-- Name: project_bindings uq_project_bindings_target; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_bindings
    ADD CONSTRAINT uq_project_bindings_target UNIQUE (project_id, category, url);


--
-- Name: recent_visits uq_recent_visits_target; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recent_visits
    ADD CONSTRAINT uq_recent_visits_target UNIQUE (principal_id, kind, object_id);


--
-- Name: scenario_asset_imports uq_scenario_import_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scenario_asset_imports
    ADD CONSTRAINT uq_scenario_import_key UNIQUE (project_id, package_id, source_scenario_id);


--
-- Name: suites uq_suites_project_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.suites
    ADD CONSTRAINT uq_suites_project_name UNIQUE (project_id, name);


--
-- Name: user_prefs user_prefs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_prefs
    ADD CONSTRAINT user_prefs_pkey PRIMARY KEY (user_id, key);


--
-- Name: user_stars user_stars_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_stars
    ADD CONSTRAINT user_stars_pkey PRIMARY KEY (user_id, scenario_id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: webhook_deliveries webhook_deliveries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT webhook_deliveries_pkey PRIMARY KEY (id);


--
-- Name: ix_access_tokens_principal; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_access_tokens_principal ON public.access_tokens USING btree (principal_id, revoked_at);


--
-- Name: ix_access_tokens_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_access_tokens_project_id ON public.access_tokens USING btree (project_id);


--
-- Name: ix_account_combos_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_account_combos_project_id ON public.account_combos USING btree (project_id);


--
-- Name: ix_activity_events_actor_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_activity_events_actor_created ON public.activity_events USING btree (actor_id, created_at);


--
-- Name: ix_activity_events_resource; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_activity_events_resource ON public.activity_events USING btree (resource_type, resource_id);


--
-- Name: ix_aop_batch; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_aop_batch ON public.adaptation_ops USING btree (batch_id);


--
-- Name: ix_audit_action; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_action ON public.audit_logs USING btree (action, created_at);


--
-- Name: ix_audit_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_created ON public.audit_logs USING btree (created_at);


--
-- Name: ix_audit_resource; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_resource ON public.audit_logs USING btree (resource_type, resource_id);


--
-- Name: ix_auth_accounts_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_auth_accounts_owner_id ON public.auth_accounts USING btree (owner_id);


--
-- Name: ix_auth_accounts_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_auth_accounts_project_id ON public.auth_accounts USING btree (project_id);


--
-- Name: ix_board_cards_author_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_board_cards_author_id ON public.board_cards USING btree (author_id);


--
-- Name: ix_board_cards_subject; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_board_cards_subject ON public.board_cards USING btree (subject_kind, subject_id);


--
-- Name: ix_composer_data_sets_dataset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_composer_data_sets_dataset_id ON public.composer_data_sets USING btree (dataset_id);


--
-- Name: ix_composer_data_sets_scenario_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_composer_data_sets_scenario_id ON public.composer_data_sets USING btree (scenario_id);


--
-- Name: ix_composer_run_schemes_scheme_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_composer_run_schemes_scheme_id ON public.composer_run_schemes USING btree (scheme_id);


--
-- Name: ix_composer_scenarios_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_composer_scenarios_owner_id ON public.composer_scenarios USING btree (owner_id);


--
-- Name: ix_composer_scenarios_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_composer_scenarios_project_id ON public.composer_scenarios USING btree (project_id);


--
-- Name: ix_composer_scenarios_scenario_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_composer_scenarios_scenario_id ON public.composer_scenarios USING btree (scenario_id);


--
-- Name: ix_composer_system_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_composer_system_gin ON public.composer_scenarios USING gin (system jsonb_path_ops);


--
-- Name: ix_composer_tags_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_composer_tags_gin ON public.composer_scenarios USING gin (tags jsonb_path_ops);


--
-- Name: ix_constant_entries_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_constant_entries_owner_id ON public.constant_entries USING btree (owner_id);


--
-- Name: ix_deployments_env_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_deployments_env_id ON public.deployments USING btree (env_id);


--
-- Name: ix_exec_configs_principal_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_exec_configs_principal_id ON public.exec_configs USING btree (principal_id);


--
-- Name: ix_exec_configs_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_exec_configs_project_id ON public.exec_configs USING btree (project_id);


--
-- Name: ix_execution_events_labels; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_execution_events_labels ON public.execution_events USING btree (execution_id, category, unit);


--
-- Name: ix_execution_events_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_execution_events_ts ON public.execution_events USING btree (ts);


--
-- Name: ix_execution_events_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_execution_events_type ON public.execution_events USING btree (execution_id, event_type);


--
-- Name: ix_execution_jobs_status_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_execution_jobs_status_id ON public.execution_jobs USING btree (status, id);


--
-- Name: ix_executions_batch_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_executions_batch_id ON public.executions USING btree (batch_id);


--
-- Name: ix_executions_caller; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_executions_caller ON public.executions USING btree (token_id);


--
-- Name: ix_executions_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_executions_owner_id ON public.executions USING btree (owner_id, id);


--
-- Name: ix_executions_project_id_snapshot; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_executions_project_id_snapshot ON public.executions USING btree (project_id_snapshot);


--
-- Name: ix_executions_scenario_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_executions_scenario_id ON public.executions USING btree (scenario_id);


--
-- Name: ix_executions_suite; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_executions_suite ON public.executions USING btree (suite_id);


--
-- Name: ix_identity_project_grants_identity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_identity_project_grants_identity_id ON public.identity_project_grants USING btree (identity_id);


--
-- Name: ix_identity_project_grants_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_identity_project_grants_project_id ON public.identity_project_grants USING btree (project_id);


--
-- Name: ix_identity_service_env; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_identity_service_env ON public.service_identities USING btree (base_service, env_id);


--
-- Name: ix_integration_subscription_due; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_integration_subscription_due ON public.integration_subscriptions USING btree (state, enabled, next_run_at);


--
-- Name: ix_integration_subscriptions_exec_config_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_integration_subscriptions_exec_config_id ON public.integration_subscriptions USING btree (exec_config_id);


--
-- Name: ix_integration_tasks_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_integration_tasks_project_id ON public.integration_tasks USING btree (project_id);


--
-- Name: ix_notifications_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_user ON public.notifications USING btree (user_id, id);


--
-- Name: ix_project_bindings_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_project_bindings_scope ON public.project_bindings USING btree (project_id, category, sort_order);


--
-- Name: ix_project_disposal_due; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_project_disposal_due ON public.project_disposal_steps USING btree (status, next_retry_at);


--
-- Name: ix_project_members_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_project_members_user ON public.project_members USING btree (user_id);


--
-- Name: ix_project_promotions_applicant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_project_promotions_applicant_id ON public.project_promotions USING btree (applicant_id);


--
-- Name: ix_project_promotions_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_project_promotions_project_id ON public.project_promotions USING btree (project_id);


--
-- Name: ix_project_promotions_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_project_promotions_status ON public.project_promotions USING btree (status);


--
-- Name: ix_projects_kind; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_projects_kind ON public.projects USING btree (kind);


--
-- Name: ix_projects_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_projects_owner_id ON public.projects USING btree (owner_id);


--
-- Name: ix_recent_visits_principal_visited; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_recent_visits_principal_visited ON public.recent_visits USING btree (principal_id, visited_at);


--
-- Name: ix_report_definitions_owner; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_definitions_owner ON public.report_definitions USING btree (owner_id);


--
-- Name: ix_report_definitions_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_definitions_owner_id ON public.report_definitions USING btree (owner_id);


--
-- Name: ix_report_definitions_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_definitions_project_id ON public.report_definitions USING btree (project_id);


--
-- Name: ix_scenario_imports_project; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scenario_imports_project ON public.scenario_asset_imports USING btree (project_id);


--
-- Name: ix_scheme_combo_zone; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheme_combo_zone ON public.composer_run_schemes USING btree (project_id, account_combo_id);


--
-- Name: ix_scheme_repair_events_scheme; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheme_repair_events_scheme ON public.scheme_repair_events USING btree (scheme_id, id);


--
-- Name: ix_scheme_scenario_zone; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheme_scenario_zone ON public.composer_run_schemes USING btree (project_id, scenario_id);


--
-- Name: ix_ser_endpoint; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ser_endpoint ON public.scenario_endpoint_refs USING btree (endpoint_id);


--
-- Name: ix_snap_batch; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_snap_batch ON public.adaptation_snapshots USING btree (batch_id);


--
-- Name: ix_suite_members_scenario; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_suite_members_scenario ON public.suite_members USING btree (scenario_id);


--
-- Name: ix_suites_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_suites_owner_id ON public.suites USING btree (owner_id);


--
-- Name: ix_suites_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_suites_project_id ON public.suites USING btree (project_id);


--
-- Name: ix_system_env_instances_env_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_system_env_instances_env_id ON public.system_env_instances USING btree (env_id);


--
-- Name: ix_system_env_instances_group_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_system_env_instances_group_id ON public.system_env_instances USING btree (group_id);


--
-- Name: ix_system_env_instances_system; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_system_env_instances_system ON public.system_env_instances USING btree (system);


--
-- Name: ix_users_role; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_users_role ON public.users USING btree (role);


--
-- Name: ix_users_username; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_users_username ON public.users USING btree (username);


--
-- Name: ix_webhook_delivery_due; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_webhook_delivery_due ON public.webhook_deliveries USING btree (status, next_retry_at);


--
-- Name: uq_account_combos_default; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_account_combos_default ON public.account_combos USING btree (project_id) WHERE is_default;


--
-- Name: uq_account_default; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_account_default ON public.auth_accounts USING btree (owner_id, project_id, system) NULLS NOT DISTINCT WHERE is_default;


--
-- Name: uq_board_cards_root; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_board_cards_root ON public.board_cards USING btree (subject_kind, subject_id) WHERE (is_root IS TRUE);


--
-- Name: uq_combo_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_combo_project_id ON public.account_combos USING btree (project_id, id);


--
-- Name: uq_environments_default; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_environments_default ON public.environments USING btree (is_default) WHERE is_default;


--
-- Name: uq_exec_configs_principal_default; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_exec_configs_principal_default ON public.exec_configs USING btree (principal_id) WHERE (is_default AND (principal_id IS NOT NULL));


--
-- Name: uq_exec_configs_principal_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_exec_configs_principal_name ON public.exec_configs USING btree (principal_id, name) WHERE (principal_id IS NOT NULL);


--
-- Name: uq_exec_configs_project_default; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_exec_configs_project_default ON public.exec_configs USING btree (project_id) WHERE (is_default AND (project_id IS NOT NULL));


--
-- Name: uq_exec_configs_project_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_exec_configs_project_name ON public.exec_configs USING btree (project_id, name) WHERE (project_id IS NOT NULL);


--
-- Name: uq_execution_event_seq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_execution_event_seq ON public.execution_events USING btree (execution_id, seq);


--
-- Name: uq_execution_row_seq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_execution_row_seq ON public.execution_rows USING btree (execution_id, seq);


--
-- Name: uq_execution_step_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_execution_step_key ON public.execution_steps USING btree (execution_id, row_seq, unit, attempt, step_id);


--
-- Name: uq_executions_token_client_ref; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_executions_token_client_ref ON public.executions USING btree (token_id, client_ref) WHERE ((token_id IS NOT NULL) AND (client_ref IS NOT NULL));


--
-- Name: uq_executions_user_client_ref; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_executions_user_client_ref ON public.executions USING btree (owner_id, client_ref) WHERE ((token_id IS NULL) AND (client_ref IS NOT NULL));


--
-- Name: uq_executor_instance_generation; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_executor_instance_generation ON public.executor_instances USING btree (instance_id, epoch);


--
-- Name: uq_integration_subscription; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_integration_subscription ON public.integration_subscriptions USING btree (template_id, holder_id);


--
-- Name: uq_notification_batch; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_notification_batch ON public.notifications USING btree (user_id, type, batch_id) WHERE (batch_id IS NOT NULL);


--
-- Name: uq_project_disposal_step; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_project_disposal_step ON public.project_disposal_steps USING btree (project_id, step);


--
-- Name: uq_projects_name_normal; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_projects_name_normal ON public.projects USING btree (name) WHERE ((kind)::text = 'normal'::text);


--
-- Name: uq_projects_name_private; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_projects_name_private ON public.projects USING btree (owner_id, name) WHERE ((kind)::text = 'private'::text);


--
-- Name: uq_projects_private_default; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_projects_private_default ON public.projects USING btree (owner_id) WHERE (((kind)::text = 'private'::text) AND is_default);


--
-- Name: uq_projects_public_kind; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_projects_public_kind ON public.projects USING btree (kind) WHERE ((kind)::text = 'public'::text);


--
-- Name: uq_run_scheme_default; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_run_scheme_default ON public.composer_run_schemes USING btree (scenario_id) WHERE (is_default IS TRUE);


--
-- Name: uq_run_scheme_scenario_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_run_scheme_scenario_name ON public.composer_run_schemes USING btree (scenario_id, name);


--
-- Name: uq_scenario_project_scenario_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_scenario_project_scenario_id ON public.composer_scenarios USING btree (project_id, scenario_id);


--
-- Name: uq_suites_project_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_suites_project_id ON public.suites USING btree (project_id, id);


--
-- Name: uq_token_scope_alias; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_token_scope_alias ON public.access_token_scopes USING btree (token_id, alias_name);


--
-- Name: uq_token_scope_auth; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_token_scope_auth ON public.access_token_scopes USING btree (token_id, auth_id);


--
-- Name: uq_users_display_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_users_display_name ON public.users USING btree (display_name) WHERE ((display_name)::text <> ''::text);


--
-- Name: composer_scenarios trg_composer_scenarios_revision; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_composer_scenarios_revision BEFORE UPDATE ON public.composer_scenarios FOR EACH ROW EXECUTE FUNCTION public.scenario_advance_revision();


--
-- Name: exec_configs trg_exec_configs_revision; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_exec_configs_revision BEFORE UPDATE ON public.exec_configs FOR EACH ROW EXECUTE FUNCTION public.exec_config_advance_revision();


--
-- Name: executions trg_execution_once_written; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_execution_once_written BEFORE UPDATE ON public.executions FOR EACH ROW EXECUTE FUNCTION public.execution_guard_once_written();


--
-- Name: integration_tasks trg_integration_tasks_revision; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_integration_tasks_revision BEFORE UPDATE ON public.integration_tasks FOR EACH ROW EXECUTE FUNCTION public.integration_template_advance_revision();


--
-- Name: projects trg_project_admin_invariant; Type: TRIGGER; Schema: public; Owner: -
--

CREATE CONSTRAINT TRIGGER trg_project_admin_invariant AFTER INSERT OR UPDATE OF status ON public.projects DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.project_admin_invariant();


--
-- Name: projects trg_project_kind_immutable; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_project_kind_immutable BEFORE UPDATE OF kind ON public.projects FOR EACH ROW EXECUTE FUNCTION public.project_kind_immutable();


--
-- Name: project_members trg_project_member_admin_invariant; Type: TRIGGER; Schema: public; Owner: -
--

CREATE CONSTRAINT TRIGGER trg_project_member_admin_invariant AFTER INSERT OR DELETE OR UPDATE ON public.project_members DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.project_member_admin_invariant();


--
-- Name: project_members trg_project_member_kind_guard; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_project_member_kind_guard BEFORE INSERT OR UPDATE OF project_id, user_id, role ON public.project_members FOR EACH ROW EXECUTE FUNCTION public.project_member_kind_guard();


--
-- Name: users trg_user_active_admin_invariant; Type: TRIGGER; Schema: public; Owner: -
--

CREATE CONSTRAINT TRIGGER trg_user_active_admin_invariant AFTER UPDATE OF is_active ON public.users DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.user_active_admin_invariant();


--
-- Name: users trg_user_default_space_invariant; Type: TRIGGER; Schema: public; Owner: -
--

CREATE CONSTRAINT TRIGGER trg_user_default_space_invariant AFTER INSERT OR UPDATE OF is_system ON public.users DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.user_default_space_invariant();


--
-- Name: access_token_scopes access_token_scopes_alias_name_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_token_scopes
    ADD CONSTRAINT access_token_scopes_alias_name_fkey FOREIGN KEY (alias_name) REFERENCES public.service_identities(alias_name) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: access_token_scopes access_token_scopes_auth_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_token_scopes
    ADD CONSTRAINT access_token_scopes_auth_id_fkey FOREIGN KEY (auth_id) REFERENCES public.auth_accounts(id) ON DELETE CASCADE;


--
-- Name: access_token_scopes access_token_scopes_token_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_token_scopes
    ADD CONSTRAINT access_token_scopes_token_id_fkey FOREIGN KEY (token_id) REFERENCES public.access_tokens(id) ON DELETE CASCADE;


--
-- Name: access_tokens access_tokens_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_tokens
    ADD CONSTRAINT access_tokens_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: access_tokens access_tokens_holder_pending_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_tokens
    ADD CONSTRAINT access_tokens_holder_pending_id_fkey FOREIGN KEY (holder_pending_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: account_combos account_combos_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account_combos
    ADD CONSTRAINT account_combos_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: account_combos account_combos_updated_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account_combos
    ADD CONSTRAINT account_combos_updated_by_id_fkey FOREIGN KEY (updated_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: activity_events activity_events_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_events
    ADD CONSTRAINT activity_events_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: adaptation_batches adaptation_batches_operator_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adaptation_batches
    ADD CONSTRAINT adaptation_batches_operator_id_fkey FOREIGN KEY (operator_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: audit_logs audit_logs_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: auth_accounts auth_accounts_env_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_accounts
    ADD CONSTRAINT auth_accounts_env_id_fkey FOREIGN KEY (env_id) REFERENCES public.environments(id);


--
-- Name: auth_accounts auth_accounts_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_accounts
    ADD CONSTRAINT auth_accounts_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: board_cards board_cards_author_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.board_cards
    ADD CONSTRAINT board_cards_author_id_fkey FOREIGN KEY (author_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: carry_global_defaults carry_global_defaults_updated_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carry_global_defaults
    ADD CONSTRAINT carry_global_defaults_updated_by_id_fkey FOREIGN KEY (updated_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: carry_service_bindings carry_service_bindings_updated_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carry_service_bindings
    ADD CONSTRAINT carry_service_bindings_updated_by_id_fkey FOREIGN KEY (updated_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: composer_data_sets composer_data_sets_scenario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_data_sets
    ADD CONSTRAINT composer_data_sets_scenario_id_fkey FOREIGN KEY (scenario_id) REFERENCES public.composer_scenarios(scenario_id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: composer_scenarios composer_scenarios_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_scenarios
    ADD CONSTRAINT composer_scenarios_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: composer_scenarios composer_scenarios_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_scenarios
    ADD CONSTRAINT composer_scenarios_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: constant_entries constant_entries_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.constant_entries
    ADD CONSTRAINT constant_entries_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: deployments deployments_env_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.deployments
    ADD CONSTRAINT deployments_env_id_fkey FOREIGN KEY (env_id) REFERENCES public.environments(id) ON DELETE CASCADE;


--
-- Name: environments environments_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.environments
    ADD CONSTRAINT environments_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id);


--
-- Name: execution_event_evidence execution_event_evidence_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_event_evidence
    ADD CONSTRAINT execution_event_evidence_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id) ON DELETE CASCADE;


--
-- Name: execution_events execution_events_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_events
    ADD CONSTRAINT execution_events_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id) ON DELETE CASCADE;


--
-- Name: execution_jobs execution_jobs_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_jobs
    ADD CONSTRAINT execution_jobs_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id) ON DELETE CASCADE;


--
-- Name: execution_rows execution_rows_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_rows
    ADD CONSTRAINT execution_rows_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id) ON DELETE CASCADE;


--
-- Name: execution_snapshots execution_snapshots_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_snapshots
    ADD CONSTRAINT execution_snapshots_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id) ON DELETE CASCADE;


--
-- Name: execution_steps execution_steps_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_steps
    ADD CONSTRAINT execution_steps_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id) ON DELETE CASCADE;


--
-- Name: executions executions_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.executions
    ADD CONSTRAINT executions_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: access_tokens fk_access_tokens_principal; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_tokens
    ADD CONSTRAINT fk_access_tokens_principal FOREIGN KEY (principal_id) REFERENCES public.users(id);


--
-- Name: access_tokens fk_access_tokens_project; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.access_tokens
    ADD CONSTRAINT fk_access_tokens_project FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE RESTRICT;


--
-- Name: exec_configs fk_exec_configs_principal; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exec_configs
    ADD CONSTRAINT fk_exec_configs_principal FOREIGN KEY (principal_id) REFERENCES public.users(id);


--
-- Name: exec_configs fk_exec_configs_project; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exec_configs
    ADD CONSTRAINT fk_exec_configs_project FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: executions fk_executions_token_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.executions
    ADD CONSTRAINT fk_executions_token_id FOREIGN KEY (token_id) REFERENCES public.access_tokens(id) ON DELETE SET NULL;


--
-- Name: integration_subscriptions fk_integration_subscription_exec_config; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_subscriptions
    ADD CONSTRAINT fk_integration_subscription_exec_config FOREIGN KEY (exec_config_id) REFERENCES public.exec_configs(id);


--
-- Name: integration_subscriptions fk_integration_subscription_holder; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_subscriptions
    ADD CONSTRAINT fk_integration_subscription_holder FOREIGN KEY (holder_id) REFERENCES public.users(id);


--
-- Name: integration_subscriptions fk_integration_subscription_template; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_subscriptions
    ADD CONSTRAINT fk_integration_subscription_template FOREIGN KEY (template_id) REFERENCES public.integration_tasks(id);


--
-- Name: integration_tasks fk_integration_tasks_token_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_tasks
    ADD CONSTRAINT fk_integration_tasks_token_id FOREIGN KEY (token_id) REFERENCES public.access_tokens(id) ON DELETE SET NULL;


--
-- Name: project_disposal_steps fk_project_disposal_steps_initiator; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_disposal_steps
    ADD CONSTRAINT fk_project_disposal_steps_initiator FOREIGN KEY (initiated_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: project_disposal_steps fk_project_disposal_steps_project; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_disposal_steps
    ADD CONSTRAINT fk_project_disposal_steps_project FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE RESTRICT;


--
-- Name: projects fk_projects_owner; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT fk_projects_owner FOREIGN KEY (owner_id) REFERENCES public.users(id);


--
-- Name: composer_run_schemes fk_scheme_combo_zone; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_run_schemes
    ADD CONSTRAINT fk_scheme_combo_zone FOREIGN KEY (project_id, account_combo_id) REFERENCES public.account_combos(project_id, id) DEFERRABLE;


--
-- Name: composer_run_schemes fk_scheme_scenario_zone; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.composer_run_schemes
    ADD CONSTRAINT fk_scheme_scenario_zone FOREIGN KEY (project_id, scenario_id) REFERENCES public.composer_scenarios(project_id, scenario_id) DEFERRABLE;


--
-- Name: suite_members fk_suite_members_scenario_zone; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.suite_members
    ADD CONSTRAINT fk_suite_members_scenario_zone FOREIGN KEY (project_id, scenario_id) REFERENCES public.composer_scenarios(project_id, scenario_id) ON DELETE CASCADE DEFERRABLE;


--
-- Name: suite_members fk_suite_members_suite_zone; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.suite_members
    ADD CONSTRAINT fk_suite_members_suite_zone FOREIGN KEY (project_id, suite_id) REFERENCES public.suites(project_id, id) ON DELETE CASCADE DEFERRABLE;


--
-- Name: webhook_deliveries fk_webhook_deliveries_subscription_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT fk_webhook_deliveries_subscription_id FOREIGN KEY (subscription_id) REFERENCES public.integration_subscriptions(id) ON DELETE SET NULL;


--
-- Name: webhook_deliveries fk_webhook_deliveries_token_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT fk_webhook_deliveries_token_id FOREIGN KEY (token_id) REFERENCES public.access_tokens(id) ON DELETE SET NULL;


--
-- Name: identity_project_grants identity_project_grants_identity_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.identity_project_grants
    ADD CONSTRAINT identity_project_grants_identity_id_fkey FOREIGN KEY (identity_id) REFERENCES public.service_identities(id) ON DELETE CASCADE;


--
-- Name: identity_project_grants identity_project_grants_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.identity_project_grants
    ADD CONSTRAINT identity_project_grants_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE CASCADE;


--
-- Name: identity_project_grants identity_project_grants_source_promotion_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.identity_project_grants
    ADD CONSTRAINT identity_project_grants_source_promotion_id_fkey FOREIGN KEY (source_promotion_id) REFERENCES public.project_promotions(id) ON DELETE SET NULL;


--
-- Name: integration_cancellation_outbox integration_cancellation_outbox_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_cancellation_outbox
    ADD CONSTRAINT integration_cancellation_outbox_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id) ON DELETE RESTRICT;


--
-- Name: integration_tasks integration_tasks_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_tasks
    ADD CONSTRAINT integration_tasks_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id);


--
-- Name: integration_tasks integration_tasks_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_tasks
    ADD CONSTRAINT integration_tasks_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: notifications notifications_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: project_bindings project_bindings_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_bindings
    ADD CONSTRAINT project_bindings_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE CASCADE;


--
-- Name: project_members project_members_added_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT project_members_added_by_fkey FOREIGN KEY (added_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: project_members project_members_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT project_members_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE CASCADE;


--
-- Name: project_members project_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT project_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: project_promotions project_promotions_applicant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_promotions
    ADD CONSTRAINT project_promotions_applicant_id_fkey FOREIGN KEY (applicant_id) REFERENCES public.users(id);


--
-- Name: project_promotions project_promotions_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.project_promotions
    ADD CONSTRAINT project_promotions_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: projects projects_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: projects projects_default_environment_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_default_environment_id_fkey FOREIGN KEY (default_environment_id) REFERENCES public.environments(id) ON DELETE SET NULL;


--
-- Name: recent_visits recent_visits_principal_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recent_visits
    ADD CONSTRAINT recent_visits_principal_id_fkey FOREIGN KEY (principal_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: recent_visits recent_visits_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recent_visits
    ADD CONSTRAINT recent_visits_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE CASCADE;


--
-- Name: report_definitions report_definitions_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_definitions
    ADD CONSTRAINT report_definitions_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: scenario_asset_imports scenario_asset_imports_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scenario_asset_imports
    ADD CONSTRAINT scenario_asset_imports_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: scenario_asset_imports scenario_asset_imports_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scenario_asset_imports
    ADD CONSTRAINT scenario_asset_imports_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: scenario_endpoint_refs scenario_endpoint_refs_scenario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scenario_endpoint_refs
    ADD CONSTRAINT scenario_endpoint_refs_scenario_id_fkey FOREIGN KEY (scenario_id) REFERENCES public.composer_scenarios(scenario_id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: service_identities service_identities_env_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_identities
    ADD CONSTRAINT service_identities_env_id_fkey FOREIGN KEY (env_id) REFERENCES public.environments(id) ON DELETE CASCADE;


--
-- Name: suites suites_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.suites
    ADD CONSTRAINT suites_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id);


--
-- Name: suites suites_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.suites
    ADD CONSTRAINT suites_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: system_env_instances system_env_instances_env_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_env_instances
    ADD CONSTRAINT system_env_instances_env_id_fkey FOREIGN KEY (env_id) REFERENCES public.environments(id) ON DELETE CASCADE;


--
-- Name: user_prefs user_prefs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_prefs
    ADD CONSTRAINT user_prefs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_stars user_stars_scenario_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_stars
    ADD CONSTRAINT user_stars_scenario_id_fkey FOREIGN KEY (scenario_id) REFERENCES public.composer_scenarios(scenario_id) ON DELETE CASCADE;


--
-- Name: user_stars user_stars_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_stars
    ADD CONSTRAINT user_stars_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: webhook_deliveries webhook_deliveries_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT webhook_deliveries_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id) ON DELETE SET NULL;


--
-- PostgreSQL database dump complete
--



INSERT INTO public.alembic_version (version_num) VALUES ('0079_project_bindings');
