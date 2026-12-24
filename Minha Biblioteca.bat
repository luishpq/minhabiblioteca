@echo off
rem Abre a Minha Biblioteca. Precisa do Python 3.9 ou mais novo (python.org).
where pyw >nul 2>nul && (start "" pyw "%~dp0biblioteca.py" & exit /b)
where pythonw >nul 2>nul && (start "" pythonw "%~dp0biblioteca.py" & exit /b)
echo Instale o Python em https://www.python.org/downloads/ e tente de novo.
pause
