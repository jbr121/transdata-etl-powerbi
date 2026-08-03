# Agendar o ETL no Windows

O script `scripts/run_etl.bat` corre o `main.py` (usa `.venv` se existir).

## Passos (Agendador de Tarefas)

1. Abre **Agendador de Tarefas**
2. **Criar Tarefa Básica**
3. Nome: `Transdata ETL MySQL`
4. Disparador: Diariamente (ex.: 06:00)
5. Ação: **Iniciar um programa**
   - Programa: caminho completo de `scripts\run_etl.bat`
   - ex.: `C:\Users\...\PROJETO POWER BI SQL TRANSDATA\scripts\run_etl.bat`
6. Em **Geral**, marca "Executar mesmo se o utilizador não tiver sessão iniciada" (opcional)
7. Garante que o MySQL está a correr nessa hora

## Teste manual

```powershell
cd "C:\Users\Setor de TI\Desktop\PROJETO POWER BI SQL TRANSDATA"
.\scripts\run_etl.bat
```

Os logs ficam em `logs/etl_YYYYMMDD.log`.
