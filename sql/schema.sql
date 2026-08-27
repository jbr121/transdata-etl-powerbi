-- Schema de referência do projeto Transdata -> MySQL
-- As tabelas de factos/cadastro são criadas/atualizadas pelo main.py (Pandas to_sql).
-- Este ficheiro documenta a base e serve para criar o database vazio.

CREATE DATABASE IF NOT EXISTS db_transdata
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

USE db_transdata;

-- Factos (carga incremental no ETL)
-- Colunas reais variam conforme o JSON da API; o pipeline normaliza "." -> "_".
-- Campos comuns garantidos pelo ETL:
--   operatorid, operator_nome
--
-- Exemplos de tabelas:
--   tb_acessos, tb_viagens, tb_turnos, tb_encerrantes, tb_caixas
--   tb_resumo_diario (gerada pelo ETL — agregacao diaria por operadora)

-- Dimensões / cadastros (carga full replace no ETL):
--   tb_linhas, tb_produtos, tb_familias, tb_tarifas, tb_tipos_turno, tb_eventos

-- Exemplo mínimo para validar a conexão:
-- SELECT COUNT(*) FROM tb_acessos;
-- SELECT operatorid, COUNT(*) FROM tb_acessos GROUP BY operatorid;
