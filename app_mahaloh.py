import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import pandas as pd
from PIL import Image, ImageTk, ImageDraw, ImageFont
import os
import json

# Biblioteca para gerar o PDF final
try:
    from reportlab.pdfgen import canvas as pdf_canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
except ImportError:
    print("Aviso: Biblioteca 'reportlab' não encontrada. O PDF não será gerado.")

CONFIG_FILE = "config.json"

class EstoqueDB:
    def __init__(self, filepath):
        self.filepath = filepath
        self.df = None
        self.COL_COD_1 = 1   # 2ª coluna (Código de Barras)
        self.COL_COD_2 = 2   # 3ª coluna (Backup)
        self.COL_NOME = 5    # 6ª coluna (Nome/Katakana/Peso)
        self.COL_P_SEM = 18  # 19ª coluna (Preço s/ Imposto)
        self.COL_P_COM = 24  # 25ª coluna (Preço c/ Imposto)
        self.carregar_dados()

    def normalizar_codigo(self, cod):
        if pd.isna(cod): return ""
        s = str(cod).strip().lstrip('0')
        return s.zfill(13) if s else ""

    def carregar_dados(self):
        try:
            self.df = pd.read_csv(self.filepath, encoding='shift_jis', header=None, dtype=str)
            self.df[self.COL_COD_1] = self.df[self.COL_COD_1].apply(self.normalizar_codigo)
            self.df[self.COL_COD_2] = self.df[self.COL_COD_2].apply(self.normalizar_codigo)
        except Exception as e:
            messagebox.showerror("Erro ao carregar", f"Não foi possível ler o arquivo:\n{e}")
            self.df = None

    def buscar(self, scaneado):
        if self.df is None: return None
        cod_norm = self.normalizar_codigo(scaneado)
        res = self.df[(self.df[self.COL_COD_1] == cod_norm) | (self.df[self.COL_COD_2] == cod_norm)]
        if not res.empty:
            p = res.iloc[0]
            return {
                "nome": str(p[self.COL_NOME]),
                "p_sem": str(p[self.COL_P_SEM]),
                "p_com": str(p[self.COL_P_COM])
            }
        return None

class AppEtiquetas:
    def __init__(self, root):
        self.root = root
        self.db = None
        self.root.title("Mahaloh - Gerador de Etiquetas Profissional")
        self.root.geometry("850x850")
        
        # Variáveis
        self.var_status_db = tk.StringVar(value="Banco de Dados: Não carregado")
        self.var_scan = tk.StringVar()
        self.var_bruto = tk.StringVar()
        self.var_l1, self.var_l2, self.var_l3 = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.var_p_sem, self.var_p_com = tk.StringVar(), tk.StringVar()

        for v in [self.var_l1, self.var_l2, self.var_l3, self.var_p_sem, self.var_p_com]:
            v.trace_add("write", self.renderizar)

        self.UI()
        self.carregar_config_inicial()

    def UI(self):
        main = ttk.Frame(self.root, padding=20)
        main.pack(fill=tk.BOTH, expand=True)

        # 0. CONFIGURAÇÃO DO BANCO DE DADOS
        f_db = ttk.Frame(main)
        f_db.pack(fill=tk.X, pady=(0, 10))
        ttk.Button(f_db, text="📂 Escolher / Atualizar Banco de Dados (Goodsmst.TXT)", command=self.selecionar_db).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Label(f_db, textvariable=self.var_status_db, foreground="blue").pack(side=tk.LEFT)

        ttk.Separator(main, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=5)

        # 1. SCANNER
        f_scan = ttk.LabelFrame(main, text=" SCANNER (Bata o código aqui) ", padding=10)
        f_scan.pack(fill=tk.X, pady=5)
        self.ent_scan = ttk.Entry(f_scan, textvariable=self.var_scan, font=("Arial", 16))
        self.ent_scan.pack(fill=tk.X)
        self.ent_scan.bind("<Return>", self.buscar_produto)

        # 2. DADOS DO BANCO
        ttk.Label(main, text="Nome Bruto no Busicom (Copie daqui):").pack(anchor=tk.W)
        ttk.Entry(main, textvariable=self.var_bruto, state='readonly', font=("Arial", 11)).pack(fill=tk.X, pady=5)

        # 3. EDITOR DE LINHAS
        tabs = ttk.Notebook(main)
        tabs.pack(fill=tk.X, pady=10)
        for i, v in enumerate([self.var_l1, self.var_l2, self.var_l3], 1):
            f = ttk.Frame(tabs, padding=10)
            tabs.add(f, text=f"Linha {i}")
            ttk.Entry(f, textvariable=v, font=("MS Gothic", 14)).pack(fill=tk.X)

        # 4. PREÇOS
        f_p = ttk.Frame(main)
        f_p.pack(fill=tk.X)
        ttk.Label(f_p, text="Preço s/ Imposto:").grid(row=0, column=0)
        ttk.Entry(f_p, textvariable=self.var_p_sem, width=15).grid(row=0, column=1, padx=5)
        ttk.Label(f_p, text="Preço c/ Imposto:").grid(row=0, column=2)
        ttk.Entry(f_p, textvariable=self.var_p_com, width=15).grid(row=0, column=3, padx=5)

        # 5. PREVIEW
        self.cnv = tk.Canvas(main, width=400, height=300, bg="gray80")
        self.cnv.pack(pady=20)

        # 6. BOTÃO IMPRIMIR
        ttk.Button(main, text="GERAR FOLHA A4 PARA IMPRESSÃO", command=self.exportar_pdf).pack(fill=tk.X, ipady=10)

    def carregar_config_inicial(self):
        """Lê o config.json para ver se já existe um banco de dados salvo."""
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    caminho_salvo = config.get('db_path', '')
                    if caminho_salvo and os.path.exists(caminho_salvo):
                        self.carregar_banco(caminho_salvo)
                    else:
                        self.var_status_db.set("Arquivo anterior não encontrado. Selecione novamente.")
            except:
                pass

    def selecionar_db(self):
        caminho = filedialog.askopenfilename(
            title="Selecione o arquivo do banco de dados",
            filetypes=[("Arquivos de Texto", "*.TXT"), ("Arquivos CSV", "*.csv"), ("Todos os arquivos", "*.*")]
        )
        if caminho:
            self.carregar_banco(caminho)
            # Salva no arquivo de configuração
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump({"db_path": caminho}, f)

    def carregar_banco(self, caminho):
        self.var_status_db.set("Carregando...")
        self.root.update()
        self.db = EstoqueDB(caminho)
        if self.db.df is not None:
            self.var_status_db.set(f"✅ Conectado: {os.path.basename(caminho)}")
            self.ent_scan.focus() # Já foca no scanner para trabalhar
        else:
            self.var_status_db.set("❌ Erro ao carregar arquivo.")

    def buscar_produto(self, e=None):
        if not self.db or self.db.df is None:
            messagebox.showwarning("Atenção", "Por favor, carregue o Banco de Dados primeiro no topo da tela!")
            return

        cod = self.var_scan.get().strip()
        p = self.db.buscar(cod)
        if p:
            self.var_bruto.set(p['nome'])
            self.var_l1.set(p['nome'])
            self.var_l2.set("")
            self.var_l3.set("")
            self.var_p_sem.set(p['p_sem'])
            self.var_p_com.set(p['p_com'])
        else:
            messagebox.showwarning("Ops", "Produto não encontrado!")
        self.var_scan.set("")

    def criar_imagem_etiqueta(self, escala=1):
        w, h = int(60*escala*4), int(45*escala*4)
        img = Image.new('RGB', (w, h), 'white')
        d = ImageDraw.Draw(img)
        b = int(2*escala*4)
        d.rectangle([0, 0, w, h], fill="white", outline="black", width=b)
        
        try:
            f_txt = ImageFont.truetype("msgothic.ttc", int(4*escala*4))
            f_preco = ImageFont.truetype("msgothic.ttc", int(12*escala*4))
            f_tax = ImageFont.truetype("msgothic.ttc", int(5*escala*4))
        except:
            f_txt = f_preco = f_tax = ImageFont.load_default()

        y = b + 10
        for v in [self.var_l1.get(), self.var_l2.get(), self.var_l3.get()]:
            if v:
                tw = d.textbbox((0,0), v, font=f_txt)[2]
                d.text(((w-tw)/2, y), v, fill="black", font=f_txt)
                y += int(5*escala*4)

        p_com = f"¥ {self.var_p_com.get()}"
        tw = d.textbbox((0,0), p_com, font=f_preco)[2]
        d.text(((w-tw)/2, h/2), p_com, fill="black", font=f_preco)

        p_sem = f"¥ {self.var_p_sem.get()} (税抜)"
        tw = d.textbbox((0,0), p_sem, font=f_tax)[2]
        d.text(((w-tw)/2, h-b-int(8*escala*4)), p_sem, fill="black", font=f_tax)
        
        return img

    def renderizar(self, *args):
        img = self.criar_imagem_etiqueta(escala=1)
        img.thumbnail((380, 280))
        self.photo = ImageTk.PhotoImage(img)
        self.cnv.delete("all")
        self.cnv.create_image(200, 150, image=self.photo)

    def exportar_pdf(self):
        caminho = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")])
        if not caminho: return
        
        self.criar_imagem_etiqueta(escala=2).save("temp_label.png")
        
        c = pdf_canvas.Canvas(caminho, pagesize=A4)
        larg, alt = A4
        for row in range(5):
            for col in range(3):
                x = 15*mm + (col * 62*mm)
                y = alt - 60*mm - (row * 47*mm)
                c.drawImage("temp_label.png", x, y, width=60*mm, height=45*mm)
        
        c.save()
        os.remove("temp_label.png") # Limpa o arquivo temporário
        messagebox.showinfo("Sucesso", "Folha A4 gerada! Agora é só abrir e imprimir.")

if __name__ == "__main__":
    root = tk.Tk()
    AppEtiquetas(root)
    root.mainloop()