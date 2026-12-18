"""Annotated, read-only screenshots. Coordinates refer to the 950 × 745 captures."""
from pathlib import Path
import tkinter as tk
from theme import PANEL, INK, SOFT, BLUE

# Caption, arrow origin and bounding box of the real control.
SCREENS = [
    ("start", [
        ("Выберите поле", (535,219), (449,113,805,151)),
        ("Улей «Авто»", (274,523), (123,548,222,587)),
        ("Один цикл", (801,490), (827,548,930,587)),
        ("Проверить план", (662,75), (666,5,819,44)),
        ("Старт", (134,611), (14,650,117,692))]),
    ("queue", [
        ("Выбор поля", (661,293), (646,352,806,391)),
        ("Добавить", (902,287), (811,352,932,391)),
        ("Выбор строки", (308,549), (79,469,393,508)),
        ("Порядок полей", (115,193), (19,151,66,249)),
        ("Сохранить", (900,87), (822,4,937,45))]),
    ("status", [
        ("Статус", (196,148), (74,53,160,91)),
        ("Показать игру", (811,477), (813,559,933,598)),
        ("На весь экран", (659,483), (696,559,811,598)),
        ("Пауза", (306,556), (286,649,422,693)),
        ("Стоп", (499,554), (424,649,554,693))]),
    ("quests", [
        ("Квесты и ИИ", (403,116), (202,51,297,91)),
        ("Выберите NPC", (391,346), (20,317,320,357)),
        ("Автовизит", (399,241), (22,261,321,287)),
        ("Старт квестов", (98,194), (20,100,321,141)),
        ("Чтение журнала", (593,481), (337,557,932,598))]),
    ("tasks", [
        ("Выбор задачи", (187,206), (23,134,277,174)),
        ("Проверьте путь", (522,466), (306,374,777,411)),
        ("Интервал", (366,309), (411,200,600,235)),
        ("Задержка", (851,295), (725,201,918,235)),
        ("Проверить план", (645,83), (666,5,819,44))]),
    ("system", [
        ("Система", (574,84), (644,52,731,91)),
        ("Клавиатура", (794,208), (223,105,924,150)),
        ("Сохранить", (886,88), (822,4,937,45)),
        ("Проверка шкалы", (181,399), (25,274,189,315)),
        ("Остановить", (562,553), (422,649,555,693))]),
]


def annotate(canvas, photo, marks, scale=1, active=None):
    canvas.delete("all")
    canvas.create_image(0,0,image=photo,anchor="nw")
    for number,(_,origin,box) in enumerate(marks,1):
        if active and active!=number:
            continue
        x,y=[v*scale for v in origin]
        l,t,r,b=[v*scale for v in box]
        # Point at the nearest edge, keeping all button text visible.
        tx,ty=max(l,min(r,x)),max(t,min(b,y))
        color="#ffdc60"
        for stroke,width in (("#101318",5),(color,2)):
            canvas.create_rectangle(l,t,r,b,outline=stroke,width=width)
            canvas.create_line(x,y,tx,ty,fill=stroke,width=width+1,arrow="last",
                               arrowshape=(11,13,6) if width==5 else (9,10,4))
        radius=11 if scale<1 else 15
        canvas.create_oval(x-radius,y-radius,x+radius,y+radius,fill=color,outline="#101318",width=2)
        canvas.create_text(x,y,text=str(number),fill="#101318",font="Inter 10 bold")


def illustration(body,index):
    name,marks=SCREENS[index]
    original=tk.PhotoImage(master=body,file=str(Path(__file__).with_name("guide_images")/(name+".png")))
    panel=tk.Frame(body,bg=PANEL)
    preview=tk.Canvas(panel,width=475,height=373,highlightthickness=0,cursor="hand2")
    preview.pack(side="left")
    preview.photo=original.subsample(2)
    annotate(preview,preview.photo,marks,.5)
    keys=tk.Frame(panel,bg=PANEL)
    keys.pack(side="left",padx=(8,0))

    def zoom(active=None):
        win=tk.Toplevel(panel)
        win.title("Nectar Macro • "+(marks[active-1][0] if active else "Подсказки"))
        win.configure(bg=PANEL)
        win.transient(body.winfo_toplevel())
        win.bind("<Escape>",lambda e:win.destroy())
        bar=tk.Frame(win,bg=PANEL)
        bar.pack(fill="x")
        screen=tk.Canvas(win,width=min(950,win.winfo_screenwidth()-60),
                         height=min(745,win.winfo_screenheight()-160),highlightthickness=0,
                         scrollregion=(0,0,950,745),bg=PANEL,cursor="fleur")
        screen.pack()
        screen.bind("<Button-1>",lambda e:screen.scan_mark(e.x,e.y))
        screen.bind("<B1-Motion>",lambda e:screen.scan_dragto(e.x,e.y,gain=1))
        screen.bind("<Button-4>",lambda e:screen.yview_scroll(-1,"units"))
        screen.bind("<Button-5>",lambda e:screen.yview_scroll(1,"units"))
        def show(i):
            annotate(screen,original,marks,active=i)
            screen.update_idletasks()
            x,y=marks[i-1][1] if i else (0,0)
            screen.xview_moveto(max(0,x-screen.winfo_width()/2)/950)
            screen.yview_moveto(max(0,y-screen.winfo_height()/2)/745)
            info.configure(text=marks[i-1][0] if i else "Снимок экрана")
        for i in range(len(marks)+1):
            tk.Button(bar,text=str(i) if i else "Все",command=lambda n=i:show(n),
                      relief="flat",fg=INK,bg=BLUE,padx=10).pack(side="left",padx=2,pady=4)
        info=tk.Label(bar,bg=PANEL,fg=INK)
        info.pack(side="left",padx=10)
        tk.Button(bar,text="Закрыть   Esc",command=win.destroy).pack(side="right")
        show(active)
        win.focus_set()
    preview.bind("<Button-1>",lambda e:zoom())
    tk.Label(keys,text="Куда нажать",bg=PANEL,fg=INK,font="Inter 10 bold").pack(anchor="w",pady=6)
    for i,(caption,_,_) in enumerate(marks,1):
        tk.Button(keys,text=f"{i}  {caption}",command=lambda n=i:zoom(n),fg="#ffdc60",
                  font="Inter 9",bg=PANEL,activebackground=BLUE,activeforeground=INK,
                  relief="flat",cursor="hand2",anchor="w",padx=0).pack(fill="x",pady=3)
    tk.Button(keys,text="Увеличить ↗",command=zoom,relief="flat",bg=BLUE,fg=INK,
              cursor="hand2").pack(fill="x",pady=8)
    tk.Button(keys,text="К шагам ↓",command=lambda:body.yview("2.0"),relief="flat",
              bg=PANEL,fg=SOFT,cursor="hand2").pack(fill="x")
    for w in (preview,panel,keys,*keys.winfo_children()):
        w.bind("<Button-4>",lambda e:body.yview_scroll(-3,"units"))
        w.bind("<Button-5>",lambda e:body.yview_scroll(3,"units"))
    return panel
