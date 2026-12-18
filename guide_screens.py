"""Annotated, read-only screenshots. Coordinates refer to the 1104 × 804 captures."""
from pathlib import Path
import tkinter as tk
from theme import PANEL, INK, SOFT, BLUE

# Caption, arrow origin and bounding box of the real control.
SCREENS = [('start',
  [('Выберите поле', (350, 166), (90, 148, 288, 312)),
   ('Улей «Авто»', (260, 544), (129, 604, 223, 638)),
   ('Один цикл', (922, 552), (979, 610, 1074, 632)),
   ('Проверить план', (800, 104), (844, 8, 975, 46)),
   ('Старт', (146, 666), (24, 706, 99, 744))]),
 ('queue',
  [('Выбор поля', (850, 290), (832, 364, 988, 400)),
   ('Добавить', (1030, 286), (996, 363, 1086, 401)),
   ('Выбор строки', (264, 550), (74, 443, 390, 483)),
   ('Порядок полей', (132, 132), (18, 150, 62, 242)),
   ('Сохранить', (1020, 106), (983, 8, 1080, 46))]),
 ('status',
  [('Статус', (158, 152), (66, 56, 124, 99)),
   ('Показать игру', (1000, 520), (963, 609, 1076, 641)),
   ('На весь экран', (850, 515), (844, 609, 957, 641)),
   ('Пауза', (230, 624), (251, 706, 333, 744)),
   ('Стоп', (430, 620), (341, 706, 418, 744))]),
 ('quests',
  [('Квесты и ИИ', (382, 118), (174, 56, 268, 99)),
   ('Выберите NPC', (412, 370), (32, 331, 326, 365)),
   ('Автовизит', (410, 255), (32, 275, 326, 297)),
   ('Старт квестов', (136, 207), (32, 112, 326, 150)),
   ('Чтение журнала', (601, 504), (348, 606, 1072, 638))]),
 ('tasks',
  [('Выбор задачи', (190, 246), (30, 142, 287, 182)),
   ('Проверьте путь', (522, 492), (318, 388, 810, 410)),
   ('Интервал', (375, 324), (421, 248, 678, 282)),
   ('Задержка', (890, 342), (805, 248, 1062, 282)),
   ('Проверить план', (736, 88), (844, 8, 975, 46))]),
 ('system',
  [('Система', (552, 88), (617, 56, 689, 99)),
   ('Клавиатура', (842, 226), (233, 121, 1070, 161)),
   ('Сохранить', (970, 100), (983, 8, 1080, 46)),
   ('Проверка шкалы', (210, 416), (34, 292, 174, 330)),
   ('Остановить', (466, 620), (341, 706, 418, 744))])]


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
        color="#ffca60"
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
    preview=tk.Canvas(panel,width=368,height=268,highlightthickness=0,cursor="hand2")
    preview.pack(side="left")
    preview.photo=original.subsample(3)
    annotate(preview,preview.photo,marks,1/3)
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
        screen=tk.Canvas(win,width=min(1104,win.winfo_screenwidth()-60),
                         height=min(804,win.winfo_screenheight()-160),highlightthickness=0,
                         scrollregion=(0,0,1104,804),bg=PANEL,cursor="fleur")
        screen.pack()
        screen.bind("<Button-1>",lambda e:screen.scan_mark(e.x,e.y))
        screen.bind("<B1-Motion>",lambda e:screen.scan_dragto(e.x,e.y,gain=1))
        screen.bind("<Button-4>",lambda e:screen.yview_scroll(-1,"units"))
        screen.bind("<Button-5>",lambda e:screen.yview_scroll(1,"units"))
        def show(i):
            annotate(screen,original,marks,active=i)
            screen.update_idletasks()
            x,y=marks[i-1][1] if i else (0,0)
            screen.xview_moveto(max(0,x-screen.winfo_width()/2)/1104)
            screen.yview_moveto(max(0,y-screen.winfo_height()/2)/804)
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
        tk.Button(keys,text=f"{i}  {caption}",command=lambda n=i:zoom(n),fg="#ffca60",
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
