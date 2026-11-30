-- 建库脚本（MySQL 8.0 版）。字段与 SQLite 版一一对应，改表时两边一起改。
-- 用法：mysql -uroot -p < db/schema_mysql.sql

CREATE DATABASE IF NOT EXISTS bi_platform
    DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE bi_platform;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS report_revision;
DROP TABLE IF EXISTS knowledge_rule;
DROP TABLE IF EXISTS faq;
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS query_log;
DROP TABLE IF EXISTS report;
DROP TABLE IF EXISTS data_dictionary;
DROP TABLE IF EXISTS metric;
DROP TABLE IF EXISTS sales_target;
DROP TABLE IF EXISTS sales_order;
DROP TABLE IF EXISTS datasource;
DROP TABLE IF EXISTS `user`;
DROP TABLE IF EXISTS department;
DROP TABLE IF EXISTS enterprise;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE enterprise (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(80)  NOT NULL,
    code        VARCHAR(40)  NOT NULL UNIQUE,
    industry    VARCHAR(40),
    contact     VARCHAR(40),
    status      TINYINT      NOT NULL DEFAULT 1,
    created_at  VARCHAR(19)  NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE department (
    id            BIGINT AUTO_INCREMENT PRIMARY KEY,
    enterprise_id BIGINT      NOT NULL,
    name          VARCHAR(80) NOT NULL,
    code          VARCHAR(40),
    manager       VARCHAR(40),
    parent_id     BIGINT      NOT NULL DEFAULT 0,
    status        TINYINT     NOT NULL DEFAULT 1,
    KEY idx_department_enterprise (enterprise_id),
    CONSTRAINT fk_department_enterprise FOREIGN KEY (enterprise_id) REFERENCES enterprise(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE `user` (
    id            BIGINT AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(32)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    display_name  VARCHAR(40),
    role          VARCHAR(10)  NOT NULL DEFAULT 'analyst',
    enterprise_id BIGINT       NOT NULL DEFAULT 1,
    department_id BIGINT,
    status        TINYINT      NOT NULL DEFAULT 1,
    token_version INT          NOT NULL DEFAULT 0,
    created_at    VARCHAR(19)  NOT NULL,
    KEY idx_user_enterprise (enterprise_id),
    CONSTRAINT fk_user_enterprise FOREIGN KEY (enterprise_id) REFERENCES enterprise(id),
    CONSTRAINT fk_user_department FOREIGN KEY (department_id) REFERENCES department(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE datasource (
    id            BIGINT AUTO_INCREMENT PRIMARY KEY,
    enterprise_id BIGINT       NOT NULL,
    name          VARCHAR(80)  NOT NULL,
    type          VARCHAR(20)  NOT NULL DEFAULT 'sqlite',
    host          VARCHAR(120),
    port          INT,
    db_name       VARCHAR(64),
    username      VARCHAR(64),
    status        TINYINT      NOT NULL DEFAULT 1,
    description   VARCHAR(200),
    created_at    VARCHAR(19)  NOT NULL,
    KEY idx_datasource_enterprise (enterprise_id),
    CONSTRAINT fk_datasource_enterprise FOREIGN KEY (enterprise_id) REFERENCES enterprise(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE sales_order (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_no        VARCHAR(40)  NOT NULL,
    order_date      VARCHAR(10)  NOT NULL,
    enterprise_id   BIGINT       NOT NULL,
    department_id   BIGINT       NOT NULL,
    department_name VARCHAR(80)  NOT NULL,
    region          VARCHAR(20)  NOT NULL,
    channel         VARCHAR(20)  NOT NULL,
    category        VARCHAR(20)  NOT NULL,
    product         VARCHAR(80),
    customer        VARCHAR(80),
    quantity        INT          NOT NULL,
    unit_price      DOUBLE       NOT NULL,
    amount          DOUBLE       NOT NULL,
    cost            DOUBLE       NOT NULL,
    status          VARCHAR(10)  NOT NULL DEFAULT 'paid',
    KEY idx_sales_date (order_date),
    KEY idx_sales_region (region),
    KEY idx_sales_category (category),
    KEY idx_sales_enterprise_date (enterprise_id, order_date),
    CONSTRAINT fk_sales_enterprise FOREIGN KEY (enterprise_id) REFERENCES enterprise(id),
    CONSTRAINT fk_sales_department FOREIGN KEY (department_id) REFERENCES department(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE sales_target (
    id            BIGINT AUTO_INCREMENT PRIMARY KEY,
    enterprise_id BIGINT       NOT NULL,
    department_id BIGINT       NOT NULL,
    month         VARCHAR(7)   NOT NULL,
    target_amount DOUBLE       NOT NULL,
    KEY idx_target_enterprise_month (enterprise_id, month),
    CONSTRAINT fk_target_enterprise FOREIGN KEY (enterprise_id) REFERENCES enterprise(id),
    CONSTRAINT fk_target_department FOREIGN KEY (department_id) REFERENCES department(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE metric (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    code        VARCHAR(40)  NOT NULL UNIQUE,
    name        VARCHAR(80)  NOT NULL,
    category    VARCHAR(20),
    expr        VARCHAR(500) NOT NULL,
    table_name  VARCHAR(64)  NOT NULL DEFAULT 'sales_order',
    base_where  VARCHAR(300) NOT NULL DEFAULT '',
    unit        VARCHAR(10)  NOT NULL DEFAULT '元',
    definition  VARCHAR(500),
    formula     VARCHAR(300),
    caliber     VARCHAR(500),
    aliases     VARCHAR(300),
    dims        VARCHAR(200),
    status      TINYINT      NOT NULL DEFAULT 1,
    updated_at  VARCHAR(19)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE data_dictionary (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    table_name  VARCHAR(64) NOT NULL,
    column_name VARCHAR(64) NOT NULL,
    data_type   VARCHAR(40),
    comment     VARCHAR(200)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE report (
    id            BIGINT AUTO_INCREMENT PRIMARY KEY,
    title         VARCHAR(60) NOT NULL,
    enterprise_id BIGINT       NOT NULL,
    author_id     BIGINT       NOT NULL,
    period        VARCHAR(20),
    question      VARCHAR(200),
    content_md    MEDIUMTEXT,
    status        VARCHAR(20) NOT NULL DEFAULT 'draft',
    author        VARCHAR(40),
    created_at    VARCHAR(19) NOT NULL,
    updated_at    VARCHAR(19),
    KEY idx_report_enterprise (enterprise_id),
    KEY idx_report_author (author_id),
    CONSTRAINT fk_report_enterprise FOREIGN KEY (enterprise_id) REFERENCES enterprise(id),
    CONSTRAINT fk_report_author FOREIGN KEY (author_id) REFERENCES user(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE query_log (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id     BIGINT,
    question    VARCHAR(200),
    metric_code VARCHAR(40),
    sql_text    MEDIUMTEXT,
    row_count   INT,
    elapsed_ms  INT,
    status      VARCHAR(20),
    created_at  VARCHAR(19) NOT NULL,
    KEY idx_query_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE faq (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    question    VARCHAR(200) NOT NULL,
    metric_code VARCHAR(40),
    category    VARCHAR(20),
    hit_count   INT NOT NULL DEFAULT 0,
    status      TINYINT NOT NULL DEFAULT 1,
    created_at  VARCHAR(19) NOT NULL,
    KEY idx_faq_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE knowledge_rule (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    title       VARCHAR(80) NOT NULL,
    content     VARCHAR(1000) NOT NULL,
    status      TINYINT NOT NULL DEFAULT 1,
    updated_at  VARCHAR(19)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE report_revision (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    report_id   BIGINT NOT NULL,
    content_md  MEDIUMTEXT,
    editor_id   BIGINT,
    editor      VARCHAR(40),
    created_at  VARCHAR(19) NOT NULL,
    KEY idx_revision_report (report_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE audit_log (
    id         BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id    BIGINT,
    username   VARCHAR(32),
    action     VARCHAR(20)  NOT NULL,
    resource   VARCHAR(40),
    item_id    BIGINT,
    detail     VARCHAR(300),
    ip         VARCHAR(64),
    created_at VARCHAR(19)  NOT NULL,
    KEY idx_audit_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
