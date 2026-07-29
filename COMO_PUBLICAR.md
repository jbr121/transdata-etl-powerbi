# Como publicar no GitHub (1 vez)

O projeto já está com commit local seguro (sem .env).

## Passos

1. Abre: https://github.com/new
2. Repository name: `transdata-etl-powerbi`
3. Publico
4. NÃO marques "Add a README" (já temos ficheiros)
5. Clica Create repository
6. Neste PowerShell (nesta pasta), corre:

```powershell
cd "C:\Users\Setor de TI\Desktop\PROJETO POWER BI SQL TRANSDATA"

# Troca SEU_USUARIO pelo teu user do GitHub
git remote remove origin 2>$null
git remote add origin https://github.com/SEU_USUARIO/transdata-etl-powerbi.git
git push -u origin main
```

7. Se pedir login, entra com a conta GitHub (ou Personal Access Token).

## Depois do push

- Edita o README no GitHub e troca `SEU_USUARIO` pelo teu user
- No LinkedIn: cola o link do repositório
