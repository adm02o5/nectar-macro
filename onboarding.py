"""First-run walkthrough anchored to the live controls. Never sends game input."""
import os
from pathlib import Path
import tkinter as tk
from theme import BLUE, PANEL, INK, SOFT, button

ACCENT="#ffca60"


class Tour:
    def __init__(self, app, tabs):
        self.app, self.tabs = app, tabs
        base = os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config"
        self.marker = Path(base)/"nectar-macro"/"tour-v1.done"
        self.active = False
        self.job = None
        self.pending = None
        if not self.marker.exists():
            self.pending = app.after(350, self.begin)

    def begin(self):
        a = self.app
        if self.pending:
            a.after_cancel(self.pending)
            self.pending = None
        if self.active or a.closing:
            return
        if a.busy or a.grab_current():
            a.write("Обучение доступно после остановки сбора и закрытия диалогов.")
            return
        self.active = True
        g = a.gather
        g.stamps.close()
        self.tabs.select(g.page)
        self.steps = [
            (g.choice if g.name else g.extra, "Выберите поле" if g.name else "Добавьте поле",
             "Нажмите на наклейку, чтобы выбрать поле. Для первого сбора подойдёт Pine Tree Forest. Сейчас просто нажимайте «Далее»." if g.name else
             "Очередь пуста. После обучения выберите Pine Tree Forest здесь и нажмите «Добавить»."),
            (g.hive, "Укажите улей",
             "При новом входе выберите «Авто». Если вы уже в игре, укажите номер занятого улья слева направо, глядя на соты."),
            (g.once, "Попробуйте один цикл",
             "Оставьте эту галочку для пробного запуска. Макрос остановится после первого цикла сбора."),
            (a.plan_btn, "Проверьте план",
             "Эта кнопка покажет выбранные поля и задачи. Если для задачи нет пути, отключите её перед стартом."),
            (a.start_btn, "Запустите сбор",
             "После обучения нажмите «Старт». Sober откроется в фоне. Для сбора по заданиям используйте соседнюю кнопку «Выполнять квесты»."),
            (a.view_btn, "Посмотрите, как идёт сбор",
             "Здесь откроется вкладка «Статус». Нажмите «Показать игру». F2 ставит сбор на паузу, F1 продолжает, F3 во время работы закрывает Roblox. «Готово» закроет только обучение."),
        ]
        self.index = 0
        self.edges = [tk.Frame(a,bg=ACCENT) for _ in range(4)]
        self.box = tk.Frame(a,bg=PANEL,highlightthickness=1,highlightbackground=ACCENT,
                            padx=16,pady=12,takefocus=True)
        self.arrow = tk.Canvas(a,width=34,height=40,bg=PANEL,highlightthickness=0)
        self.count = tk.Label(self.box,bg=PANEL,fg=ACCENT,font="Inter 9 bold")
        self.count.pack(anchor="w")
        self.title = tk.Label(self.box,bg=PANEL,fg=INK,font="Inter 14 bold")
        self.title.pack(anchor="w",pady=4)
        self.text = tk.Label(self.box,bg=PANEL,fg=SOFT,wraplength=365,justify="left",anchor="w")
        self.text.pack(fill="x")
        row = tk.Frame(self.box,bg=PANEL)
        row.pack(fill="x",pady=(14,0))
        self.skip = button(row,"Пропустить",self.finish,PANEL,SOFT)
        self.back = button(row,"Назад",lambda:self.go(-1))
        self.next = button(row,"Далее  →",lambda:self.go(1),BLUE)
        self.next.pack_configure(side="right",padx=0)
        for key,action in (("<Escape>",self.finish),("<Right>",lambda:self.go(1)),
                           ("<Left>",lambda:self.go(-1)),("<Return>",lambda:self.go(1))):
            self.box.bind(key,lambda e,fn=action:fn())
        self.box.bind("<Tab>",lambda e:"break")
        self.box.bind("<ISO_Left_Tab>",lambda e:"break")
        self.resize = a.bind("<Configure>",self.on_resize,add="+")
        self.go(0)
        self.box.grab_set()
        self.box.focus_set()

    def on_resize(self,event):
        if self.active and event.widget is self.app:
            if self.job:
                self.app.after_cancel(self.job)
            self.job=self.app.after(30,self.position)

    def go(self,delta):
        self.index=max(0,self.index+delta)
        if self.index>=len(self.steps):
            self.finish()
            return
        _,title,text=self.steps[self.index]
        self.count.configure(text=f"Знакомство с Nectar Macro    •    {self.index+1} из {len(self.steps)}")
        self.title.configure(text=title)
        self.text.configure(text=text)
        self.back.configure(state="normal" if self.index else "disabled")
        self.next.configure(text="Готово" if self.index==len(self.steps)-1 else "Далее  →")
        self.app.update_idletasks()
        self.position()

    def position(self):
        if self.job:
            self.app.after_cancel(self.job)
            self.job=None
        if not self.active:
            return
        a=self.app
        target=self.steps[self.index][0]
        x=target.winfo_rootx()-a.winfo_rootx()-3
        y=target.winfo_rooty()-a.winfo_rooty()-3
        w,h=target.winfo_width()+6,target.winfo_height()+6
        for edge,(dx,dy,width,height) in zip(self.edges,[(0,0,w,3),(0,h-3,w,3),(0,0,3,h),(w-3,0,3,h)]):
            edge.place(x=x+dx,y=y+dy,width=width,height=height)
            edge.lift()
        width=max(410,self.box.winfo_reqwidth())
        height=self.box.winfo_reqheight()
        mid=x+w//2
        left=max(8,min(mid-width//2,a.winfo_width()-width-8))
        below=y+h+42+height<a.winfo_height()
        top=y+h+40 if below else y-height-40
        self.box.place(x=left,y=top,width=width,height=height)
        self.box.lift()
        self.arrow.place(x=mid-17,y=y+h if below else y-40,width=34,height=40)
        self.arrow.delete("all")
        self.arrow.create_line(17,35 if below else 5,17,3 if below else 37,
                               width=4,arrow="last",arrowshape=(11,13,6),fill=ACCENT)
        self.app.tk.call("raise",self.arrow._w)

    def finish(self):
        self.active=False
        self.app.unbind("<Configure>",self.resize)
        if self.job:
            self.app.after_cancel(self.job)
            self.job=None
        self.box.grab_release()
        for widget in [self.box,self.arrow,*self.edges]:
            widget.destroy()
        self.tabs.focus_set()
        try:
            self.marker.parent.mkdir(parents=True,exist_ok=True)
            self.marker.write_text("done\n")
        except OSError:
            self.app.write("Не удалось запомнить прохождение обучения. Оно появится снова при запуске.")
