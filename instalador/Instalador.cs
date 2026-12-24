// Um código, dois programas: com o pacote embutido é o instalador; sem ele, é o desinstalador.
// Instala só para o usuário atual, sem pedir administrador. C# 5, para compilar com o csc que vem no Windows.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Minha Biblioteca")]
[assembly: AssemblyProduct("Minha Biblioteca")]

static class Programa
{
    const string Nome = "Minha Biblioteca";
    const string Chave = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\MinhaBiblioteca";
    static string pasta = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "MinhaBiblioteca");
    static bool completa = true;        // com /pasta= fora do lugar padrão, não cria atalhos nem registro

    static string[] Atalhos
    {
        get
        {
            return new[] { Environment.SpecialFolder.DesktopDirectory, Environment.SpecialFolder.Programs }
                .Select(p => Path.Combine(Environment.GetFolderPath(p), Nome + ".lnk")).ToArray();
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        Application.EnableVisualStyles();
        bool atualizar = args.Contains("/atualizar"), quieto = atualizar || args.Contains("/quieto");
        string outra = args.FirstOrDefault(a => a.StartsWith("/pasta="));
        if (outra != null)
        {
            string p = Path.GetFullPath(outra.Substring(7)).TrimEnd('\\');
            completa = string.Equals(p, pasta, StringComparison.OrdinalIgnoreCase);
            pasta = p;
        }
        try
        {
            using (Stream pacote = Assembly.GetExecutingAssembly().GetManifestResourceStream("pacote.zip"))
                return pacote == null ? Desinstalar(quieto) : Instalar(pacote, atualizar, quieto);
        }
        catch (Exception e)
        {
            MessageBox.Show("Não deu certo: " + e.Message + "\n\nSeus livros não foram alterados.", Nome, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static bool Nosso(string p) { return File.Exists(Path.Combine(p, "biblioteca.py")) && File.Exists(Path.Combine(p, "Desinstalar.exe")); }

    static int Instalar(Stream pacote, bool atualizar, bool quieto)
    {
        if (!quieto && MessageBox.Show("Instalar a Minha Biblioteca neste computador?\n\nEla ganha um ícone na área de trabalho e no menu Iniciar. Seus livros não são alterados.",
                Nome, MessageBoxButtons.OKCancel, MessageBoxIcon.Question) != DialogResult.OK) return 2;
        if (Directory.Exists(pasta) && Directory.EnumerateFileSystemEntries(pasta).Any() && !Nosso(pasta))
            throw new Exception("a pasta " + pasta + " já existe e tem outros arquivos.");
        Form aviso = quieto ? null : Aviso("Instalando a Minha Biblioteca");
        string nova = pasta + ".nova", velha = pasta + ".velha";
        Apagar(nova);
        Directory.CreateDirectory(nova);
        using (var zip = new ZipArchive(pacote)) zip.ExtractToDirectory(nova);
        if (atualizar) Thread.Sleep(1000);      // dá tempo de o programa responder à janela antes de ser encerrado
        Encerrar();
        if (!Directory.Exists(pasta) && Directory.Exists(velha)) Directory.Move(velha, pasta);    // uma troca anterior parou no meio
        Apagar(velha);
        if (Directory.Exists(pasta)) Mover(pasta, velha);
        try { Mover(nova, pasta); }
        catch { if (Directory.Exists(velha)) Directory.Move(velha, pasta); throw; }
        try { Apagar(velha); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        if (completa) Registrar(atualizar);
        Process.Start(new ProcessStartInfo(Path.Combine(pasta, @"python\pythonw.exe"), "biblioteca.py" + (atualizar ? " --continuar" : Extra()))
            { WorkingDirectory = pasta, UseShellExecute = false });
        if (aviso != null) aviso.Close();
        return 0;
    }

    static string Extra() { return completa ? "" : " --continuar"; }

    static void Registrar(bool atualizar)
    {
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        foreach (string a in Atalhos)
        {
            if (atualizar && !File.Exists(a)) continue;     // respeita o atalho que a pessoa apagou
            dynamic l = shell.CreateShortcut(a);
            l.TargetPath = Path.Combine(pasta, @"python\pythonw.exe");
            l.Arguments = "biblioteca.py";
            l.WorkingDirectory = pasta;
            l.IconLocation = Path.Combine(pasta, "icone.ico");
            l.Description = "Ver e ler seus livros";
            l.Save();
        }
        using (RegistryKey k = Registry.CurrentUser.CreateSubKey(Chave))
        {
            k.SetValue("DisplayName", Nome);
            k.SetValue("DisplayVersion", File.ReadAllText(Path.Combine(pasta, "versao.txt")).Trim());
            k.SetValue("DisplayIcon", Path.Combine(pasta, "icone.ico"));
            k.SetValue("InstallLocation", pasta);
            k.SetValue("UninstallString", "\"" + Path.Combine(pasta, "Desinstalar.exe") + "\"");
            k.SetValue("NoModify", 1); k.SetValue("NoRepair", 1);
        }
    }

    static int Desinstalar(bool quieto)
    {
        string aqui = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        completa = string.Equals(aqui, pasta, StringComparison.OrdinalIgnoreCase);
        if (!Nosso(aqui)) throw new Exception("este desinstalador precisa ficar na pasta do programa.");
        if (!quieto && MessageBox.Show("Desinstalar a Minha Biblioteca?\n\nSeus livros, favoritos e progresso ficam guardados.",
                Nome, MessageBoxButtons.OKCancel, MessageBoxIcon.Question) != DialogResult.OK) return 2;
        pasta = aqui;
        Encerrar();
        if (completa)
        {
            foreach (string a in Atalhos) File.Delete(a);
            Registry.CurrentUser.DeleteSubKeyTree(Chave, false);
        }
        // um programa não apaga a si mesmo: o cmd termina o serviço logo depois
        Process.Start(new ProcessStartInfo("cmd.exe", "/c ping -n 3 127.0.0.1 >nul & rmdir /s /q \"" + aqui + "\"")
            { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
        return 0;
    }

    static void Encerrar()
    {
        foreach (Process p in Process.GetProcessesByName("pythonw"))
        {
            try
            {
                if (!p.MainModule.FileName.StartsWith(pasta + "\\", StringComparison.OrdinalIgnoreCase)) continue;
                p.Kill(); p.WaitForExit(5000);
            }
            catch (System.ComponentModel.Win32Exception) { }    // processo de outro usuário
            catch (InvalidOperationException) { }               // já terminou
        }
    }

    static void Mover(string de, string para)
    {
        for (int n = 0; ; n++)
        {
            try { Directory.Move(de, para); return; }
            catch (IOException) { if (n == 20) throw; }                     // o antivírus pode segurar arquivos recém-criados
            catch (UnauthorizedAccessException) { if (n == 20) throw; }
            Thread.Sleep(500);
        }
    }

    static void Apagar(string p) { if (Directory.Exists(p)) Directory.Delete(p, true); }

    static Form Aviso(string texto)
    {
        var f = new Form { Text = Nome, ClientSize = new Size(340, 90), FormBorderStyle = FormBorderStyle.FixedDialog, ControlBox = false, StartPosition = FormStartPosition.CenterScreen };
        f.Controls.Add(new Label { Text = texto, Font = new Font("Segoe UI", 11), TextAlign = ContentAlignment.MiddleCenter, Dock = DockStyle.Fill });
        f.Show(); f.Refresh();
        return f;
    }
}
