# Minha Biblioteca

Um programa simples para ver e ler os livros que já estão nas pastas do seu computador.

- **Aponte as pastas** e pronto: cada subpasta vira uma categoria. Nenhum arquivo é movido, renomeado ou alterado.
- **Leia aqui mesmo**: EPUB, MOBI, CBR, CBZ e PDF, com letra e papel ajustáveis. EPUB, MOBI e quadrinhos voltam de onde você parou.
- **Encontre rápido**: busca por título ou autor, filtros por formato e situação, favoritos.
- **Fica no seu computador**: sem conta, sem internet e sem rastreamento.

## Como usar

1. Instale o [Python](https://www.python.org/downloads/) 3.9 ou mais novo (Windows 10 ou 11). Nada mais é necessário.
2. Baixe este repositório e dê dois cliques em `Minha Biblioteca.bat`.
3. Clique em **Escolher pasta** e aponte para os seus livros.

O programa abre em uma janela própria do Edge ou do Chrome e se encerra sozinho alguns minutos depois que você a fecha.

## Bom saber

- Arquivos chamados `SOBRENOME, Nome - Título.epub` mostram autor e título separados. Outros nomes aparecem como título.
- Pastas que começam com `_` ou `.` são ignoradas.
- Livros que estão só na nuvem (OneDrive) aparecem na lista sem ser baixados. A capa é criada quando você abre o livro.
- Livros protegidos (DRM), como os comprados na loja do Kindle, só abrem no aplicativo da loja. Alguns MOBI e AZW3 mais novos também não são lidos.
- O PDF abre no leitor do próprio navegador, que não informa em que página você parou.
- Pastas escolhidas, favoritos, progresso e capas ficam em `.minhabiblioteca`, na sua pasta de usuário, fora deste repositório.

## Para quem programa

Só biblioteca padrão do Python e JavaScript puro, sem etapa de build. O servidor atende apenas em `127.0.0.1`.

| Arquivo | O que faz |
| --- | --- |
| `biblioteca.py` | servidor local, varredura das pastas e estado |
| `livros.py` | leitura de EPUB, MOBI, CBR e CBZ |
| `capas.ps1` | miniaturas das capas, com as APIs do Windows |
| `web/` | interface |
| `teste.py` | teste automático: `python teste.py` |
