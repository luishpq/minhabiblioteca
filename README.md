# Minha Biblioteca

Um programa simples para ver e ler os livros que já estão nas pastas do seu computador.

- **Aponte as pastas** e pronto: cada subpasta vira uma categoria. Nenhum arquivo é movido, renomeado ou alterado.
- **Leia aqui mesmo**: EPUB, MOBI, CBR, CBZ e PDF, com letra e papel ajustáveis. EPUB, MOBI e quadrinhos voltam de onde você parou.
- **Explore**: ao clicar em um livro, a página dele mostra a série, outros do mesmo autor e livros parecidos.
- **Livros em papel**: uma estante em 3D mostra os livros físicos pela lombada e avisa quais você também tem em digital. A lista fica em `_Minha Biblioteca/estante.json`, na sua pasta de livros. Para usar a foto da lombada de verdade, ponha `lombadas/<id do livro>.jpg` ali ao lado e, no item da lista, `"r"`: a largura dividida pela altura.
- **Encontre rápido**: busca por título ou autor, filtros por formato e situação, favoritos.
- **Fica no seu computador**: sem conta e sem rastreamento. A internet só é usada para ver se há versão nova.

## Como usar

1. Baixe `Instalar-Minha-Biblioteca.exe` na página de **Releases** e dê dois cliques. Não precisa de administrador nem de mais nada (Windows 10 ou 11).
2. Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações** e em **Executar assim mesmo**. O aviso aparece porque o instalador não tem assinatura digital paga.
3. Clique em **Escolher pasta** e aponte para os seus livros.

O programa abre em uma janela própria do Edge ou do Chrome e se encerra sozinho alguns minutos depois que você a fecha.

**Atualizar:** quando há versão nova, aparece um ícone de download na barra lateral. Um clique atualiza e reabre o programa, sem perder favoritos nem progresso.

**Desinstalar:** em Configurações do Windows, Aplicativos. Seus livros não são tocados.

## Bom saber

- Arquivos chamados `SOBRENOME, Nome - Título.epub` mostram autor e título separados. Outros nomes aparecem como título.
- Pastas que começam com `_` ou `.` são ignoradas.
- Livros que estão só na nuvem (OneDrive) aparecem na lista sem ser baixados. A capa é criada quando você abre o livro.
- Livros protegidos (DRM), como os comprados na loja do Kindle, só abrem no aplicativo da loja.
- O PDF abre no leitor do próprio navegador, que não informa em que página você parou.
- Pastas escolhidas, favoritos, progresso e capas ficam em `.minhabiblioteca`, na sua pasta de usuário, fora deste repositório.

## Para quem programa

Só biblioteca padrão do Python e JavaScript puro. Para rodar sem instalar, use `Minha Biblioteca.bat` (precisa do Python 3.9 ou mais novo). O servidor atende apenas em `127.0.0.1`.

| Arquivo | O que faz |
| --- | --- |
| `biblioteca.py` | servidor local, varredura das pastas e estado |
| `livros.py` | leitura de EPUB, MOBI, CBR e CBZ |
| `capas.ps1` | miniaturas das capas, com as APIs do Windows |
| `web/` | interface |
| `instalador/` | instalador, desinstalador e o script que os gera |
| `teste.py` | teste automático: `python teste.py` |

Para lançar uma versão: mude `VERSAO` em `biblioteca.py`, rode o teste, faça commit e push, e rode `python instalador/construir.py --publicar`.
