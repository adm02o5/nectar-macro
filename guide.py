"""Offline onboarding. Navigation only, no game input or settings changes."""
import tkinter as tk
from guide_screens import illustration
from theme import BG, PANEL, SOFT, GOLD, INK, SURFACE, BLUE, button

CHAPTERS = [
    ("Первый запуск", "Первый сбор в Pine Tree Forest", "Pine Tree Forest", [
        ("Подготовьте игру", "Войдите в Roblox через Sober, выберите английский интерфейс игры и закройте обычное окно Sober. Начните с пустым рюкзаком."),
        ("Выберите клавиатуру", "В «Системе» укажите физическую клавиатуру для F1–F3. Для распознавания используется отдельный экран 1280 × 1040."),
        ("Выберите поле", "В разделе «Сбор» нажмите на наклейку поля, выберите Pine Tree Forest и оставьте только его в очереди. После конвертации сбор повторяется. Для нового входа выберите улей «Авто»."),
        ("Проверьте план и нажмите «Старт»", "Игра запустится в фоне. Макрос попробует измерить скорость и занять улей. Следите за первым проходом через «Статус» → «Показать игру». Если персонаж сбился, нажмите F3.")], "Сбор"),
    ("Поля и очередь", "Как настроить сбор", "Sunflower Field", [
        ("Замена и добавление", "Нажмите на наклейку и прокрутите список колёсиком, чтобы сменить поле. Чтобы оставить его и добавить второе, выберите наклейку рядом с «Добавить» и нажмите эту кнопку."),
        ("Порядок посещений", "Выберите строку в очереди. Стрелки слева меняют порядок, минус справа удаляет поле из этой строки. «Визитов» задаёт число посещений подряд. После последнего поля очередь начинается заново."),
        ("Движение и лимиты", "Паттерн — схема ходьбы на поле. Для начала оставьте Squares. Сбор заканчивается по первому включённому лимиту. Укажите 0 в «Минутах» и «Кругах», чтобы собирать до заданного процента заполнения рюкзака."),
        ("Возврат к улью", "Проверьте столбец «Возврат». Если обратного пути нет, макрос остановится на поле с пыльцой. Даже готовый путь стоит проверить в игре.")], "Сбор"),
    ("Улей и управление", "Игра в фоне", "Clover Field", [
        ("Как выбрать улей", "Номера идут слева направо, если смотреть на соты. При новом входе «Авто» проверяет места 4, 5, 6, 3, 2, 1. В уже открытой игре укажите фактически занятое место, если оно неизвестно макросу."),
        ("Как посмотреть игру", "На вкладке «Статус» нажмите «Показать игру». Двойной щелчок разворачивает просмотр, Esc возвращает в панель. «Скрыть игру» выключает только просмотр."),
        ("Пауза и остановка", "F2 ставит сбор на паузу, F1 продолжает, F3 останавливает. Во время запуска можно нажать «Стоп» внизу. «Стоп» закрывает Roblox. «На рабочий стол» открывает игру в отдельном окне KDE."),
        ("Как завершить сеанс", "Закройте исходное окно Nectar Macro и подтвердите закрытие Sober. Если открыто несколько панелей, управляйте сбором только из одной.")], "Статус"),
    ("Квесты", "Как выполнять задания", "Dandelion Field", [
        ("Подготовьте очередь", "Добавьте в «Сбор» поля из задания. Макрос ищет в английском журнале цели сбора на конкретных полях и Honey Tokens. Для токенов включите подход к ним в «Квесты и ИИ»."),
        ("Нажмите «Выполнять квесты»", "Кнопка вверху запускает сбор по общему журналу. Чтобы он работал и при обычном старте, включите соответствующую галочку в «Настройки ИИ и журнал…»."),
        ("Проверьте результат", "После конвертации макрос снова проверяет задания. Если цели не найдены, проверьте журнал и состав очереди."),
        ("Разговор с персонажем", "Выберите медведя. «Взять новый» начинает подтверждённый диалог и проверяет журнал. Если нет маршрута от вашего улья, сначала подойдите к персонажу вручную. Выдачу задания проверьте в журнале.")], "Квесты и ИИ"),
    ("Другие задачи", "События, мобы и предметы", "Mushroom Field", [
        ("Выберите задачу по значку", "Откройте «События», «Мобы», «Диспенсеры», «Бустеры» или «Кашпо». Выберите строку и проверьте доступность пути. Знак ! означает, что пути нет."),
        ("Настройте время", "«От старта» задаёт задержку первого посещения. «Интервал» — время между попытками. Для первого теста оставьте дополнительные задачи выключенными."),
        ("Проверьте условие", "Без PNG задача запускается по таймеру. Если указан PNG, макрос дополнительно ищет картинку на экране. Значок в списке служит только для выбора задачи."),
        ("Проверьте план", "Нажмите «Проверить план» вверху. Эта кнопка проверяет настройки без запуска игры. Если путь недоступен, отключите задачу и сохраните план.")], "События"),
    ("Если не работает", "Что проверить в первую очередь", "Blue Flower Field", [
        ("Игра не видна", "При открытии меню Roblox не запускается. Нажмите «Старт», затем «Статус» → «Показать игру». Если обычный Sober уже открыт, закройте его перед запуском."),
        ("Не работают горячие клавиши", "Остановите сбор кнопкой «Стоп». В «Системе» проверьте выбранную клавиатуру и доступ к ней. Сохраните изменения перед новым запуском."),
        ("Не распознаётся рюкзак", "Проверьте английский интерфейс и масштаб игры. В уже открытой сессии остановите сбор и нажмите «Проверить шкалу» в «Системе». Результат появится внизу."),
        ("Персонаж уходит не туда", "Нажмите F3. Сверьте номер улья и проверьте, не изменилась ли камера. Начните с одного поля. Сообщения под кнопками управления можно прокручивать.")], "Система"),
]


class Guide:
    def __init__(self, app, tabs):
        self.tabs=tabs
        self.page=tk.Frame(tabs,bg=PANEL,padx=12,pady=12)
        tabs.add(self.page,text="Гайд")
        side=tk.Frame(self.page,bg=BG,padx=8,pady=8)
        side.pack(side="left",fill="y",padx=(0,16))
        self.replay=button(side,"Пройти обучение",lambda:app.tour.begin(),BLUE)
        self.replay.pack_configure(side="bottom",fill="x",padx=0,pady=4)
        self.buttons=[]
        for i,(name,*_) in enumerate(CHAPTERS):
            b=button(side,f"{i+1:02}   {name}",lambda n=i:self.show(n),animate=False)
            b.configure(anchor="w",width=21)
            b.pack_configure(side="top",fill="x",padx=0,pady=3)
            self.buttons.append(b)
        self.icons=app.gather.stamps.large
        self.heading=tk.Label(self.page,bg=PANEL,fg=INK,font="Inter 15 bold",
                              anchor="w",compound="left")
        self.heading.pack(fill="x")
        nav=tk.Frame(self.page,bg=PANEL)
        nav.pack(side="bottom",fill="x",pady=(8,0))
        self.open_btn=button(nav,"",self.open,BLUE)
        self.next_btn=button(nav,"",lambda:self.show((self.index+1)%len(CHAPTERS)))
        self.next_btn.pack_configure(side="right",padx=0)
        self.body=tk.Text(self.page,wrap="word",width=1,height=1,bg=PANEL,fg=SOFT,
                          relief="flat",spacing2=2,spacing3=5,padx=3)
        bar=tk.Scrollbar(self.page,command=self.body.yview)
        bar.pack(side="right",fill="y")
        self.body.configure(yscrollcommand=bar.set)
        self.body.pack(fill="both",expand=True)
        self.body.tag_configure("step",foreground=GOLD,font="Inter 10 bold",spacing1=5)
        self.show(0)

    def show(self,index):
        self.index=index
        _,title,icon,steps,target=CHAPTERS[index]
        for i,b in enumerate(self.buttons):
            b.configure(bg=BLUE if i==index else SURFACE,fg=INK if i==index else SOFT)
        self.icon=self.icons[icon].subsample(2)
        self.heading.configure(text="  "+title,image=self.icon)
        self.body.configure(state="normal")
        self.body.delete("1.0","end")
        self.picture=illustration(self.body,index)
        self.body.window_create("end",window=self.picture)
        self.body.insert("end","\n")
        for i,(name,step) in enumerate(steps,1):
            self.body.insert("end",f"{i}.  {name}\n","step")
            self.body.insert("end",step+"\n")
        self.body.configure(state="disabled")
        self.body.yview_moveto(0)
        self.open_btn.configure(text=f"Открыть «{target}»")
        self.next_btn.configure(text="Далее  →" if index+1<len(CHAPTERS) else "В начало")

    def open(self):
        target=CHAPTERS[self.index][-1]
        for page in self.tabs.tabs():
            if self.tabs.tab(page,"text").endswith(target):
                self.tabs.select(page)
                return
