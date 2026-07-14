"""
Модуль управления контактами с поддержкой нечёткого поиска.

Реализует полнофункциональный менеджер контактов с графическим интерфейсом,
включая операции CRUD, нечёткий поиск с коррекцией раскладки, импорт/экспорт,
сортировку, горячие клавиши и расширенную обработку ошибок.

Версия: 3.0.5
"""

import json
import os
import re
import shutil
import sys


def get_resource_path(relative_path):
    """Получить правильный путь к файлу (работает в собранном приложении)"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)
from dataclasses import dataclass, asdict
from difflib import SequenceMatcher
from typing import List, Dict, Tuple, Optional, Any
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, Toplevel, filedialog



# ============================================================================
# КОНФИГУРАЦИЯ
# ============================================================================

class Config:
    """Глобальные настройки приложения."""

    # Цветовая схема
    COLORS = {
        'primary': '#0066CC',
        'success': '#28a745',
        'danger': '#dc3545',
        'warning': '#ffc107',
        'info': '#17a2b8',
        'dark': '#1a1a2e',
        'light_bg': '#F8F9FA',
        'dark_bg': '#2b2b2b'
    }

    # Шрифты
    FONTS = {
        'header': ('Arial', 16, 'bold'),
        'title': ('Arial', 14, 'bold'),
        'subheader': ('Arial', 12, 'bold'),
        'normal': ('Arial', 10),
        'small': ('Arial', 9),
        'mono': ('Consolas', 10)
    }

    # Пути
    STORAGE_FILE = "contacts.json"
    BACKUP_DIR = "backups"
    EXPORT_DIR = "exports"

    # Ограничения
    MAX_SEARCH_HISTORY = 10
    MIN_PHONE_LENGTH = 5


# ============================================================================
# МОДЕЛИ ДАННЫХ
# ============================================================================

@dataclass
class Contact:
    """
    Модель контакта.

    Attributes:
        name: Имя контакта
        phone: Номер телефона
        email: Адрес электронной почты (опционально)
        category: Категория/группа контакта
        created_at: Дата создания
    """
    name: str
    phone: str
    email: str = ""
    category: str = "Без категории"
    created_at: str = ""

    def to_dict(self) -> Dict[str, str]:
        """Преобразует контакт в словарь для сериализации."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Contact':
        """Создаёт контакт из словаря."""
        return cls(
            name=data.get('name', ''),
            phone=data.get('phone', ''),
            email=data.get('email', ''),
            category=data.get('category', 'Без категории'),
            created_at=data.get('created_at', '')
        )


# ============================================================================
# ВАЛИДАТОРЫ
# ============================================================================

class Validator:
    """
    Класс для валидации данных.
    """

    @staticmethod
    def validate_phone(phone: str) -> Tuple[bool, str]:
        """
        Проверяет корректность номера телефона.

        Args:
            phone: Номер телефона для проверки.

        Returns:
            Кортеж (валидность, сообщение_об_ошибке).
        """
        if not phone:
            return False, "Номер телефона обязателен"

        clean = re.sub(r'[\s\-\(\)\+]', '', phone)
        if len(clean) < Config.MIN_PHONE_LENGTH:
            return False, f"Номер должен содержать минимум {Config.MIN_PHONE_LENGTH} цифр"
        if not clean.isdigit():
            return False, "Номер должен содержать только цифры"
        return True, ""

    @staticmethod
    def validate_email(email: str) -> Tuple[bool, str]:
        """
        Проверяет корректность email.

        Args:
            email: Email для проверки.

        Returns:
            Кортеж (валидность, сообщение_об_ошибке).
        """
        if not email:
            return True, ""
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, email):
            return False, "Некорректный формат email"
        return True, ""

    @staticmethod
    def validate_name(name: str) -> Tuple[bool, str]:
        """
        Проверяет корректность имени.

        Args:
            name: Имя для проверки.

        Returns:
            Кортеж (валидность, сообщение_об_ошибке).
        """
        if not name or not name.strip():
            return False, "Имя обязательно для заполнения"
        return True, ""


# ============================================================================
# ОСНОВНОЙ КЛАСС УПРАВЛЕНИЯ КОНТАКТАМИ
# ============================================================================

class ContactManager:
    """
    Класс-контроллер для управления списком контактов.

    Обеспечивает полный цикл операций с контактами: создание, чтение,
    обновление, удаление, а также нечёткий поиск с коррекцией раскладки.
    """

    def __init__(self, storage_file: str = Config.STORAGE_FILE) -> None:
        """
        Инициализирует менеджер контактов.

        Args:
            storage_file: Путь к файлу для хранения данных.
        """
        self.storage_file: str = storage_file
        self.contacts: List[Contact] = []
        self.search_history: List[str] = []
        self.load_contacts()

        # Инициализация таблиц перекодировки раскладок клавиатуры
        self.en_to_ru: Dict[str, str] = {
            'q': 'й', 'w': 'ц', 'e': 'у', 'r': 'к', 't': 'е', 'y': 'н',
            'u': 'г', 'i': 'ш', 'o': 'щ', 'p': 'з', '[': 'х', ']': 'ъ',
            'a': 'ф', 's': 'ы', 'd': 'в', 'f': 'а', 'g': 'п', 'h': 'р',
            'j': 'о', 'k': 'л', 'l': 'д', ';': 'ж', "'": 'э',
            'z': 'я', 'x': 'ч', 'c': 'с', 'v': 'м', 'b': 'и', 'n': 'т',
            'm': 'ь', ',': 'б', '.': 'ю', '/': '.'
        }
        self.ru_to_en: Dict[str, str] = {v: k for k, v in self.en_to_ru.items()}

        # Создание директорий для бэкапов и экспорта
        os.makedirs(Config.BACKUP_DIR, exist_ok=True)
        os.makedirs(Config.EXPORT_DIR, exist_ok=True)

    def load_contacts(self) -> None:
        """
        Загружает список контактов из JSON-файла.

        В случае повреждения файла создаёт резервную копию.
        """
        if os.path.exists(self.storage_file):
            try:
                with open(self.storage_file, 'r', encoding='utf-8') as file:
                    data = json.load(file)
                    if isinstance(data, list):
                        self.contacts = [Contact.from_dict(item) for item in data]
                    else:
                        raise ValueError("Неверный формат данных")
            except (json.JSONDecodeError, ValueError) as error:
                # Создаём резервную копию повреждённого файла
                backup_name = f"{Config.BACKUP_DIR}/{os.path.basename(self.storage_file)}.backup"
                shutil.copy2(self.storage_file, backup_name)
                messagebox.showerror(
                    "Ошибка загрузки",
                    f"Файл данных повреждён.\n"
                    f"Создана резервная копия: {backup_name}\n"
                    f"Ошибка: {error}"
                )
                self.contacts = []
            except IOError as error:
                messagebox.showerror("Ошибка", f"Не удалось прочитать файл: {error}")
                self.contacts = []
        else:
            self.contacts = []

    def save_contacts(self) -> None:
        """Сохраняет текущий список контактов в JSON-файл."""
        try:
            # Создаём бэкап перед сохранением
            if os.path.exists(self.storage_file):
                backup_name = f"{Config.BACKUP_DIR}/{os.path.basename(self.storage_file)}.backup"
                shutil.copy2(self.storage_file, backup_name)

            with open(self.storage_file, 'w', encoding='utf-8') as file:
                json.dump(
                    [contact.to_dict() for contact in self.contacts],
                    file,
                    ensure_ascii=False,
                    indent=2
                )
        except IOError as error:
            messagebox.showerror("Ошибка", f"Не удалось сохранить данные: {error}")

    def fix_keyboard_layout(self, text: str) -> str:
        """
        Выполняет автоматическую коррекцию раскладки клавиатуры.

        Args:
            text: Исходная строка для анализа и преобразования.

        Returns:
            Строка с исправленной раскладкой или оригинал.
        """
        if not text:
            return text

        en_chars = sum(1 for c in text.lower() if c in self.en_to_ru)
        ru_chars = sum(1 for c in text.lower() if c in self.ru_to_en)

        if en_chars > ru_chars:
            result = ''.join(self.en_to_ru.get(c, c) for c in text.lower())
            return result
        elif ru_chars > en_chars:
            result = ''.join(self.ru_to_en.get(c, c) for c in text.lower())
            return result
        else:
            ru_result = ''.join(self.en_to_ru.get(c, c) for c in text.lower())
            en_result = ''.join(self.ru_to_en.get(c, c) for c in text.lower())

            ru_rus_count = sum(1 for c in ru_result if c in self.ru_to_en)
            en_rus_count = sum(1 for c in en_result if c in self.ru_to_en)

            return ru_result if ru_rus_count >= en_rus_count else en_result

    def normalize_phone(self, phone: str) -> str:
        """Приводит номер телефона к каноническому виду (только цифры)."""
        if not phone:
            return ""
        return re.sub(r'[^\d]', '', phone)

    def add_contact(self, name: str, phone: str, email: str = "", category: str = "") -> Tuple[bool, str]:
        """
        Добавляет новый контакт в базу данных.

        Args:
            name: Имя контакта (обязательное поле).
            phone: Номер телефона (обязательное поле).
            email: Адрес электронной почты (опционально).
            category: Категория контакта.

        Returns:
            Кортеж (успех_операции, сообщение_результата).
        """
        # Валидация
        valid, msg = Validator.validate_name(name)
        if not valid:
            return False, msg

        valid, msg = Validator.validate_phone(phone)
        if not valid:
            return False, msg

        valid, msg = Validator.validate_email(email)
        if not valid:
            return False, msg

        # Проверка на дублирование имени
        for contact in self.contacts:
            if contact.name.lower() == name.lower():
                return False, f"Контакт с именем '{name}' уже существует"

        # Проверка на дублирование телефона
        normalized_new_phone = self.normalize_phone(phone)
        for contact in self.contacts:
            if self.normalize_phone(contact.phone) == normalized_new_phone:
                return False, f"Контакт с номером '{phone}' уже существует"

        from datetime import datetime
        contact = Contact(
            name=name.strip(),
            phone=phone.strip(),
            email=email.strip(),
            category=category.strip() or "Без категории",
            created_at=datetime.now().strftime("%d.%m.%Y %H:%M")
        )

        self.contacts.append(contact)
        self.save_contacts()
        return True, f"Контакт '{name}' успешно добавлен"

    def edit_contact(self, old_name: str, new_name: str, new_phone: str,
                     new_email: str = "", new_category: str = "") -> Tuple[bool, str]:
        """
        Редактирует существующий контакт.

        Args:
            old_name: Текущее имя контакта для идентификации.
            new_name: Новое имя контакта.
            new_phone: Новый номер телефона.
            new_email: Новый адрес электронной почты.
            new_category: Новая категория контакта.

        Returns:
            Кортеж (успех_операции, сообщение_результата).
        """
        # Валидация
        valid, msg = Validator.validate_name(new_name)
        if not valid:
            return False, msg

        valid, msg = Validator.validate_phone(new_phone)
        if not valid:
            return False, msg

        valid, msg = Validator.validate_email(new_email)
        if not valid:
            return False, msg

        # Проверка конфликта имён с другими контактами
        for contact in self.contacts:
            if contact.name.lower() == new_name.lower() and contact.name != old_name:
                return False, f"Контакт с именем '{new_name}' уже существует"

        # Проверка конфликта телефонов
        normalized_new_phone = self.normalize_phone(new_phone)
        for contact in self.contacts:
            if self.normalize_phone(contact.phone) == normalized_new_phone and contact.name != old_name:
                return False, f"Контакт с номером '{new_phone}' уже существует"

        # Поиск и обновление контакта
        for contact in self.contacts:
            if contact.name == old_name:
                contact.name = new_name.strip()
                contact.phone = new_phone.strip()
                contact.email = new_email.strip()
                if new_category:
                    contact.category = new_category.strip()
                self.save_contacts()
                return True, f"Контакт '{old_name}' успешно отредактирован"

        return False, f"Контакт '{old_name}' не найден"

    def delete_contact(self, name: str) -> Tuple[bool, str]:
        """
        Удаляет контакт по имени.

        Args:
            name: Имя контакта для удаления.

        Returns:
            Кортеж (успех_операции, сообщение_результата).
        """
        initial_count = len(self.contacts)
        self.contacts = [c for c in self.contacts if c.name.lower() != name.lower()]

        if len(self.contacts) < initial_count:
            self.save_contacts()
            return True, f"Контакт '{name}' удалён"
        else:
            return False, f"Контакт '{name}' не найден"

    def delete_all_contacts(self) -> Tuple[bool, str]:
        """
        Удаляет все контакты.

        Returns:
            Кортеж (успех_операции, сообщение_результата).
        """
        if not self.contacts:
            return False, "Список контактов уже пуст"

        self.contacts = []
        self.save_contacts()
        return True, "Все контакты удалены"

    def get_all_contacts(self, sort_by: str = 'name') -> List[Contact]:
        """
        Возвращает отсортированный список контактов.

        Args:
            sort_by: Поле для сортировки ('name', 'phone', 'category').

        Returns:
            Отсортированный список контактов.
        """
        contacts = self.contacts.copy()

        if sort_by == 'name':
            contacts.sort(key=lambda x: x.name.lower())
        elif sort_by == 'phone':
            contacts.sort(key=lambda x: self.normalize_phone(x.phone))
        elif sort_by == 'category':
            contacts.sort(key=lambda x: x.category.lower())

        return contacts

    def get_contact_by_name(self, name: str) -> Optional[Contact]:
        """Возвращает контакт по точному совпадению имени."""
        for contact in self.contacts:
            if contact.name == name:
                return contact
        return None

    def get_contacts_by_category(self, category: str) -> List[Contact]:
        """Возвращает контакты определённой категории."""
        return [c for c in self.contacts if c.category.lower() == category.lower()]

    def get_categories(self) -> List[str]:
        """Возвращает список всех категорий."""
        categories = {c.category for c in self.contacts}
        return sorted(list(categories))

    def get_statistics(self) -> Dict[str, Any]:
        """
        Возвращает статистику по контактам.
        """
        stats = {
            'total': len(self.contacts),
            'with_email': sum(1 for c in self.contacts if c.email),
            'without_email': sum(1 for c in self.contacts if not c.email),
            'categories': {}
        }

        for contact in self.contacts:
            # Статистика по категориям
            stats['categories'][contact.category] = stats['categories'].get(contact.category, 0) + 1

        return stats

    def export_contacts(self, filename: str) -> Tuple[bool, str]:
        """
        Экспортирует контакты в JSON-файл.
        """
        try:
            full_path = f"{Config.EXPORT_DIR}/{filename}"
            with open(full_path, 'w', encoding='utf-8') as file:
                json.dump(
                    [contact.to_dict() for contact in self.contacts],
                    file,
                    ensure_ascii=False,
                    indent=2
                )
            return True, f"Контакты экспортированы в {full_path}"
        except IOError as error:
            return False, f"Ошибка экспорта: {error}"

    def import_contacts(self, filename: str) -> Tuple[bool, str]:
        """
        Импортирует контакты из JSON-файла.
        """
        try:
            with open(filename, 'r', encoding='utf-8') as file:
                data = json.load(file)

            if not isinstance(data, list):
                return False, "Неверный формат файла"

            imported_count = 0
            for item in data:
                contact = Contact.from_dict(item)
                # Проверка на дубликаты
                exists = any(
                    c.name.lower() == contact.name.lower() or
                    self.normalize_phone(c.phone) == self.normalize_phone(contact.phone)
                    for c in self.contacts
                )
                if not exists:
                    self.contacts.append(contact)
                    imported_count += 1

            self.save_contacts()
            return True, f"Импортировано {imported_count} контактов из {len(data)}"
        except (json.JSONDecodeError, IOError) as error:
            return False, f"Ошибка импорта: {error}"

    def add_to_search_history(self, query: str) -> None:
        """Добавляет запрос в историю поиска."""
        if not query:
            return
        if query in self.search_history:
            self.search_history.remove(query)
        self.search_history.insert(0, query)
        if len(self.search_history) > Config.MAX_SEARCH_HISTORY:
            self.search_history.pop()

    def fuzzy_search(self, query: str) -> List[Tuple[Contact, float]]:
        """
        Реализует нечёткий поиск контактов по имени и номеру телефона.

        Args:
            query: Поисковый запрос.

        Returns:
            Список кортежей (контакт, коэффициент_схожести), отсортированный
            по убыванию релевантности.
        """
        if not query:
            return [(contact, 1.0) for contact in self.contacts]

        self.add_to_search_history(query)

        results = []
        query_lower = query.lower().strip()
        query_normalized_phone = self.normalize_phone(query_lower)
        fixed_query = self.fix_keyboard_layout(query_lower)

        for contact in self.contacts:
            name_lower = contact.name.lower()
            phone_normalized = self.normalize_phone(contact.phone)
            max_similarity = 0.0

            # --- Поиск по имени ---
            # Проверка прямого вхождения
            if query_lower in name_lower:
                max_similarity = 1.0
            else:
                similarity = SequenceMatcher(None, query_lower, name_lower).ratio()
                max_similarity = max(max_similarity, similarity)

            # Проверка с исправленной раскладкой
            if fixed_query != query_lower:
                if fixed_query in name_lower:
                    max_similarity = 1.0
                else:
                    similarity = SequenceMatcher(None, fixed_query, name_lower).ratio()
                    max_similarity = max(max_similarity, similarity)

            # Поиск по отдельным словам
            if max_similarity < 0.8:
                query_words = query_lower.split()
                name_words = name_lower.split()

                for q_word in query_words:
                    if len(q_word) >= 2:
                        for n_word in name_words:
                            if q_word in n_word or n_word.startswith(q_word):
                                max_similarity = max(max_similarity, 0.75)

            # --- Поиск по номеру телефона ---
            if query_normalized_phone and len(query_normalized_phone) >= 3:
                phone_similarity = 0.0

                if query_normalized_phone == phone_normalized:
                    phone_similarity = 1.0
                elif query_normalized_phone in phone_normalized:
                    ratio = len(query_normalized_phone) / len(phone_normalized) if phone_normalized else 0
                    phone_similarity = max(phone_similarity, 0.5 + (ratio * 0.5))
                elif phone_normalized.endswith(query_normalized_phone):
                    ratio = len(query_normalized_phone) / len(phone_normalized) if phone_normalized else 0
                    phone_similarity = max(phone_similarity, 0.4 + (ratio * 0.5))
                else:
                    similarity = SequenceMatcher(None, query_normalized_phone, phone_normalized).ratio()
                    phone_similarity = max(phone_similarity, similarity * 0.9)

                if phone_similarity > 0.3:
                    max_similarity = max(max_similarity, phone_similarity)

            # --- Поиск по email ---
            if max_similarity < 0.7 and contact.email:
                email_lower = contact.email.lower()
                if query_lower in email_lower:
                    max_similarity = max(max_similarity, 0.7)

            if max_similarity > 0.0:
                results.append((contact, max_similarity))

        results.sort(key=lambda x: x[1], reverse=True)
        results = [(contact, sim) for contact, sim in results if sim >= 0.3]

        return results


# ============================================================================
# ДИАЛОГОВЫЕ ОКНА
# ============================================================================

class EditContactDialog:
    """
    Диалоговое окно для редактирования контакта с расширенными полями.
    """

    def __init__(self, parent: tk.Widget, manager: ContactManager,
                 contact: Contact, callback) -> None:
        self.parent = parent
        self.manager = manager
        self.contact = contact
        self.callback = callback

        self.dialog = Toplevel(parent)
        self.dialog.title("Редактирование контакта")
        self.dialog.geometry("450x400")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        # Центрирование
        self.dialog.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 450) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 400) // 2
        self.dialog.geometry(f"+{x}+{y}")

        self._create_widgets()

    def _create_widgets(self) -> None:
        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="Редактирование контакта", font=Config.FONTS['title']).grid(
            row=0, column=0, columnspan=2, pady=(0, 20))

        # Поля ввода
        fields = [
            ("Имя *:", "entry_name", self.contact.name),
            ("Телефон *:", "entry_phone", self.contact.phone),
            ("Email:", "entry_email", self.contact.email),
            ("Категория:", "entry_category", self.contact.category)
        ]

        for i, (label, attr, value) in enumerate(fields, 1):
            ttk.Label(main_frame, text=label, font=Config.FONTS['normal']).grid(
                row=i, column=0, sticky='e', padx=5, pady=8)
            entry = ttk.Entry(main_frame, width=35, font=Config.FONTS['normal'])
            entry.grid(row=i, column=1, sticky='w', padx=5, pady=8)
            entry.insert(0, value)
            setattr(self, attr, entry)

        # Кнопки
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=5, column=0, columnspan=2, pady=20)

        ttk.Button(btn_frame, text="Сохранить", command=self._save_contact, width=12).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Отмена", command=self.dialog.destroy, width=12).pack(side='left', padx=5)

        ttk.Label(main_frame, text="* — обязательные поля", font=Config.FONTS['small'], foreground='gray').grid(
            row=6, column=0, columnspan=2)

    def _save_contact(self) -> None:
        new_name = self.entry_name.get().strip()
        new_phone = self.entry_phone.get().strip()
        new_email = self.entry_email.get().strip()
        new_category = self.entry_category.get().strip()

        success, message = self.manager.edit_contact(
            self.contact.name, new_name, new_phone, new_email, new_category
        )

        if success:
            messagebox.showinfo("Успех", message)
            self.dialog.destroy()
            self.callback()
        else:
            messagebox.showerror("Ошибка", message)


class StatisticsDialog:
    """Диалоговое окно со статистикой."""

    def __init__(self, parent: tk.Widget, manager: ContactManager):
        self.parent = parent
        self.manager = manager

        self.dialog = Toplevel(parent)
        self.dialog.title("Статистика контактов")
        self.dialog.geometry("450x350")
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self.dialog.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 450) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 350) // 2
        self.dialog.geometry(f"+{x}+{y}")

        self._create_widgets()
        self._load_statistics()

    def _create_widgets(self):
        main_frame = ttk.Frame(self.dialog, padding="20")
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="Статистика контактов", font=Config.FONTS['title']).pack(pady=(0, 20))

        self.stats_text = scrolledtext.ScrolledText(
            main_frame,
            height=15,
            font=Config.FONTS['mono'],
            wrap=tk.WORD
        )
        self.stats_text.pack(fill='both', expand=True)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Закрыть", command=self.dialog.destroy, width=12).pack()

    def _load_statistics(self):
        stats = self.manager.get_statistics()

        text = "═" * 50 + "\n"
        text += "СТАТИСТИКА КОНТАКТОВ\n"
        text += "═" * 50 + "\n\n"

        text += f"Всего контактов: {stats['total']}\n"
        text += f"С email: {stats['with_email']}\n"
        text += f"Без email: {stats['without_email']}\n\n"

        if stats['categories']:
            text += "─" * 50 + "\n"
            text += "ПО КАТЕГОРИЯМ:\n"
            text += "─" * 50 + "\n"
            for category, count in sorted(stats['categories'].items()):
                text += f"  {category}: {count}\n"
        else:
            text += "Нет категорий для отображения\n"

        self.stats_text.insert('1.0', text)


# ============================================================================
# ГЛАВНОЕ ОКНО ПРИЛОЖЕНИЯ
# ============================================================================

class ContactManagerGUI:
    """
    Графический интерфейс пользователя для менеджера контактов.
    """

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Менеджер контактов с нечётким поиском")
        self.root.geometry("1000x750")
        self.root.resizable(True, True)

        try:
            self.root.iconbitmap(default='icon.ico')
        except:
            pass

        self.manager = ContactManager()
        self.current_sort = 'name'

        # Настройка стилей
        self._setup_styles()
        self._create_widgets()
        self._setup_shortcuts()
        self.refresh_contact_list()

    def _setup_styles(self) -> None:
        """Настройка стилей интерфейса."""
        style = ttk.Style()
        style.theme_use('clam')

        style.configure('Header.TLabel', font=Config.FONTS['header'])
        style.configure('Title.TLabel', font=Config.FONTS['title'])
        style.configure('Subheader.TLabel', font=Config.FONTS['subheader'])
        style.configure('Normal.TLabel', font=Config.FONTS['normal'])
        style.configure('Small.TLabel', font=Config.FONTS['small'])

    def _setup_shortcuts(self) -> None:
        """Настройка горячих клавиш."""
        self.root.bind('<Control-n>', lambda e: self.notebook.select(self.tab_add))
        self.root.bind('<Control-f>', lambda e: self.notebook.select(self.tab_search))
        self.root.bind('<Control-s>', lambda e: self._search_contacts_gui())
        self.root.bind('<Control-r>', lambda e: self.refresh_contact_list())
        self.root.bind('<Control-d>', lambda e: self._delete_selected_contact())
        self.root.bind('<Control-e>', lambda e: self._edit_selected_contact())
        self.root.bind('<Control-Delete>', lambda e: self._delete_all_contacts())
        self.root.bind('<Escape>', lambda e: self.root.quit())

    def _create_widgets(self) -> None:
        """Создаёт все элементы главного интерфейса."""
        # Верхняя панель с информацией
        self._create_top_toolbar()

        # Основной блок с вкладками
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill='both', expand=True, padx=10, pady=5)

        self.tab_list = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_list, text="Список контактов")

        self.tab_add = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_add, text="Добавить контакт")

        self.tab_search = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_search, text="Поиск контактов")

        self._create_list_tab()
        self._create_add_tab()
        self._create_search_tab()

    def _create_top_toolbar(self) -> None:
        """Создаёт верхнюю панель инструментов с оптимизированными кнопками."""
        toolbar = ttk.Frame(self.root)
        toolbar.pack(fill='x', padx=10, pady=5)

        # Левая часть - основные операции
        left_frame = ttk.Frame(toolbar)
        left_frame.pack(side='left')

        btn_width = 8

        btn_all = ttk.Button(left_frame, text="Все",
                   command=self.refresh_contact_list, width=btn_width)
        btn_all.pack(side='left', padx=2)

        btn_edit = ttk.Button(left_frame, text="Правка",
                   command=self._edit_selected_contact, width=btn_width)
        btn_edit.pack(side='left', padx=2)

        btn_delete = ttk.Button(left_frame, text="Удалить",
                   command=self._delete_selected_contact, width=btn_width)
        btn_delete.pack(side='left', padx=2)

        # Разделитель
        ttk.Separator(toolbar, orient='vertical').pack(side='left', padx=8, fill='y', ipady=5)

        # Сортировка
        sort_frame = ttk.Frame(toolbar)
        sort_frame.pack(side='left')

        ttk.Label(sort_frame, text="Сортировка:", font=Config.FONTS['normal']).pack(side='left', padx=(0, 5))
        self.sort_var = tk.StringVar(value="по имени")
        sort_menu = ttk.Combobox(
            sort_frame,
            textvariable=self.sort_var,
            values=["по имени", "по телефону", "по категории"],
            state="readonly",
            width=14
        )
        sort_menu.pack(side='left')
        sort_menu.bind('<<ComboboxSelected>>', lambda e: self._apply_sort())

        # Разделитель
        ttk.Separator(toolbar, orient='vertical').pack(side='left', padx=8, fill='y', ipady=5)

        # Правая часть - дополнительные функции
        right_frame = ttk.Frame(toolbar)
        right_frame.pack(side='right')

        btn_width2 = 11

        btn_stat = ttk.Button(right_frame, text="Статистика",
                   command=self._show_statistics, width=btn_width2)
        btn_stat.pack(side='left', padx=2)

        btn_export = ttk.Button(right_frame, text="Экспорт",
                   command=self._export_contacts, width=btn_width2)
        btn_export.pack(side='left', padx=2)

        btn_import = ttk.Button(right_frame, text="Импорт",
                   command=self._import_contacts, width=btn_width2)
        btn_import.pack(side='left', padx=2)

        btn_delete_all = ttk.Button(right_frame, text="Удалить все",
                   command=self._delete_all_contacts, width=btn_width2)
        btn_delete_all.pack(side='left', padx=2)

        # Горячие клавиши
        ttk.Label(right_frame, text=" | ", font=Config.FONTS['normal']).pack(side='left')
        ttk.Label(right_frame, text="Ctrl+N | Ctrl+F | Ctrl+S",
                  font=Config.FONTS['small'], foreground='gray').pack(side='left')

    def _apply_sort(self) -> None:
        """Применяет выбранную сортировку."""
        sort_map = {
            "по имени": "name",
            "по телефону": "phone",
            "по категории": "category"
        }
        self.current_sort = sort_map.get(self.sort_var.get(), "name")
        self.refresh_contact_list()

    def _create_list_tab(self) -> None:
        """Формирует вкладку со списком контактов."""
        # Таблица контактов
        columns = ('#', 'Имя', 'Телефон', 'Email', 'Категория', 'Дата создания')
        self.tree = ttk.Treeview(self.tab_list, columns=columns, show='headings', height=20)

        self.tree.heading('#', text='#')
        self.tree.heading('Имя', text='Имя')
        self.tree.heading('Телефон', text='Телефон')
        self.tree.heading('Email', text='Email')
        self.tree.heading('Категория', text='Категория')
        self.tree.heading('Дата создания', text='Дата создания')

        self.tree.column('#', width=40, anchor='center')
        self.tree.column('Имя', width=180)
        self.tree.column('Телефон', width=140)
        self.tree.column('Email', width=200)
        self.tree.column('Категория', width=100)
        self.tree.column('Дата создания', width=120, anchor='center')

        scrollbar = ttk.Scrollbar(self.tab_list, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side='left', fill='both', expand=True, padx=5, pady=5)
        scrollbar.pack(side='right', fill='y', pady=5)

        # Обработчики событий
        self.tree.bind('<Double-Button-1>', lambda e: self._edit_selected_contact())
        self.tree.bind('<Delete>', lambda e: self._delete_selected_contact())

        # Статусная строка
        status_frame = ttk.Frame(self.tab_list)
        status_frame.pack(fill='x', pady=5)

        self.status_label = ttk.Label(status_frame, text="Всего контактов: 0", font=Config.FONTS['normal'])
        self.status_label.pack(side='left', padx=10)

        ttk.Label(status_frame, text="Двойной клик - правка | Del - удалить",
                  font=Config.FONTS['small'], foreground='gray').pack(side='right', padx=10)

    def _create_add_tab(self) -> None:
        """Формирует вкладку для добавления нового контакта."""
        main_frame = ttk.Frame(self.tab_add, padding="30")
        main_frame.pack(fill='both', expand=True)

        ttk.Label(main_frame, text="Добавление нового контакта", font=Config.FONTS['header']).grid(
            row=0, column=0, columnspan=2, pady=(0, 30))

        fields = [
            ("Имя *:", "entry_name", 1),
            ("Телефон *:", "entry_phone", 2),
            ("Email:", "entry_email", 3),
            ("Категория:", "entry_category", 4)
        ]

        for label, attr, row in fields:
            ttk.Label(main_frame, text=label, font=Config.FONTS['subheader']).grid(
                row=row, column=0, sticky='e', padx=10, pady=10)
            entry = ttk.Entry(main_frame, width=50, font=Config.FONTS['normal'])
            entry.grid(row=row, column=1, sticky='w', padx=10, pady=10)
            setattr(self, attr, entry)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=5, column=0, columnspan=2, pady=30)

        ttk.Button(btn_frame, text="Добавить контакт", command=self._add_contact_gui, width=20).pack(pady=5)
        ttk.Button(btn_frame, text="Очистить поля", command=self._clear_add_form, width=20).pack(pady=2)

        ttk.Label(main_frame, text="* — обязательные поля", font=Config.FONTS['small'], foreground='gray').grid(
            row=6, column=0, columnspan=2)

    def _create_search_tab(self) -> None:
        """Формирует вкладку с функционалом нечёткого поиска."""
        main_frame = ttk.Frame(self.tab_search, padding="20")
        main_frame.pack(fill='both', expand=True)

        # Заголовок
        header_frame = ttk.Frame(main_frame)
        header_frame.pack(fill='x', pady=(0, 15))
        ttk.Label(header_frame, text="Поиск контактов", font=Config.FONTS['header']).pack(side='left')

        # Панель поиска
        search_frame = ttk.LabelFrame(main_frame, text="Поиск", padding="15")
        search_frame.pack(fill='x', pady=(0, 15))

        search_row = ttk.Frame(search_frame)
        search_row.pack(fill='x')

        ttk.Label(search_row, text="Запрос:", font=Config.FONTS['subheader']).pack(side='left', padx=(0, 10))
        self.entry_search = ttk.Entry(search_row, width=50, font=Config.FONTS['normal'])
        self.entry_search.pack(side='left', fill='x', expand=True, padx=(0, 10))
        self.entry_search.bind('<Return>', lambda e: self._search_contacts_gui())

        btn_search = ttk.Button(search_row, text="Найти", command=self._search_contacts_gui, width=10)
        btn_search.pack(side='left', padx=(0, 5))
        btn_show_all = ttk.Button(search_row, text="Все контакты", command=self._show_all_contacts, width=12)
        btn_show_all.pack(side='left')

        # История поиска
        history_frame = ttk.Frame(search_frame)
        history_frame.pack(fill='x', pady=(10, 0))

        ttk.Label(history_frame, text="История:", font=Config.FONTS['small'], foreground='gray').pack(side='left', padx=(0, 5))
        self.history_var = tk.StringVar()
        self.history_combo = ttk.Combobox(
            history_frame,
            textvariable=self.history_var,
            values=[],
            state="readonly",
            width=40
        )
        self.history_combo.pack(side='left')
        self.history_combo.bind('<<ComboboxSelected>>', lambda e: self._load_from_history())

        # Информационная панель
        info_frame = ttk.LabelFrame(main_frame, text="Информация о поиске", padding="10")
        info_frame.pack(fill='x', pady=(0, 15))

        self.info_label = ttk.Label(
            info_frame,
            text="Введите запрос для поиска. Поддерживается поиск по имени, телефону и email.",
            font=Config.FONTS['normal'],
            foreground='#555'
        )
        self.info_label.pack(anchor='w')

        # Результаты поиска
        results_frame = ttk.LabelFrame(main_frame, text="Результаты поиска", padding="10")
        results_frame.pack(fill='both', expand=True)

        stats_frame = ttk.Frame(results_frame)
        stats_frame.pack(fill='x', pady=(0, 10))
        self.stats_label = ttk.Label(stats_frame, text="", font=Config.FONTS['subheader'], foreground=Config.COLORS['primary'])
        self.stats_label.pack(anchor='w')

        self.result_text = scrolledtext.ScrolledText(
            results_frame,
            height=18,
            font=Config.FONTS['mono'],
            wrap=tk.WORD,
            bg=Config.COLORS['light_bg'],
            fg='#212529',
            insertbackground='#212529',
            relief=tk.FLAT,
            borderwidth=1
        )
        self.result_text.pack(fill='both', expand=True)

        # Настройка стилей текста
        self._configure_text_tags()

    def _configure_text_tags(self) -> None:
        """Настройка стилей для текстового поля результатов."""
        self.result_text.tag_configure('header', font=Config.FONTS['header'], foreground=Config.COLORS['dark'])
        self.result_text.tag_configure('subheader', font=Config.FONTS['subheader'], foreground=Config.COLORS['primary'])
        self.result_text.tag_configure('contact_name', font=Config.FONTS['subheader'], foreground=Config.COLORS['dark'])
        self.result_text.tag_configure('contact_phone', font=Config.FONTS['normal'], foreground=Config.COLORS['success'])
        self.result_text.tag_configure('contact_email', font=Config.FONTS['normal'], foreground=Config.COLORS['info'])
        self.result_text.tag_configure('separator', font=Config.FONTS['normal'], foreground='#dee2e6')
        self.result_text.tag_configure('note', font=Config.FONTS['small'], foreground='#6c757d')
        self.result_text.tag_configure('index', font=Config.FONTS['normal'], foreground='#6c757d')

    def _clear_add_form(self) -> None:
        """Очищает форму добавления контакта."""
        self.entry_name.delete(0, tk.END)
        self.entry_phone.delete(0, tk.END)
        self.entry_email.delete(0, tk.END)
        self.entry_category.delete(0, tk.END)

    def refresh_contact_list(self) -> None:
        """Обновляет таблицу контактов."""
        for item in self.tree.get_children():
            self.tree.delete(item)

        contacts = self.manager.get_all_contacts(self.current_sort)
        for idx, contact in enumerate(contacts, 1):
            self.tree.insert('', 'end', values=(
                idx,
                contact.name,
                contact.phone,
                contact.email or "-",
                contact.category,
                contact.created_at or "-"
            ))

        self.status_label.config(text=f"Всего контактов: {len(contacts)}")

    def _get_selected_contact(self) -> Optional[Contact]:
        """Возвращает выбранный контакт из таблицы."""
        selected = self.tree.selection()
        if not selected:
            return None
        values = self.tree.item(selected[0])['values']
        name = values[1] if values else None
        if name:
            return self.manager.get_contact_by_name(name)
        return None

    def _edit_selected_contact(self) -> None:
        """Обрабатывает редактирование выбранного контакта."""
        contact = self._get_selected_contact()
        if not contact:
            messagebox.showwarning("Предупреждение", "Выберите контакт для редактирования")
            return

        EditContactDialog(self.root, self.manager, contact, self.refresh_contact_list)

    def _delete_selected_contact(self) -> None:
        """Обрабатывает удаление выбранного контакта."""
        contact = self._get_selected_contact()
        if not contact:
            messagebox.showwarning("Предупреждение", "Выберите контакт для удаления")
            return

        if messagebox.askyesno("Подтверждение", f"Вы уверены, что хотите удалить контакт '{contact.name}'?"):
            success, message = self.manager.delete_contact(contact.name)
            if success:
                messagebox.showinfo("Успех", message)
                self.refresh_contact_list()
            else:
                messagebox.showerror("Ошибка", message)

    def _delete_all_contacts(self) -> None:
        """Обрабатывает удаление всех контактов."""
        if not self.manager.contacts:
            messagebox.showinfo("Информация", "Список контактов уже пуст")
            return

        if messagebox.askyesno("Подтверждение",
                               "Вы уверены, что хотите удалить ВСЕ контакты?\n"
                               "Это действие нельзя отменить!"):
            success, message = self.manager.delete_all_contacts()
            if success:
                messagebox.showinfo("Успех", message)
                self.refresh_contact_list()
            else:
                messagebox.showerror("Ошибка", message)

    def _add_contact_gui(self) -> None:
        """Обрабатывает добавление нового контакта."""
        name = self.entry_name.get().strip()
        phone = self.entry_phone.get().strip()
        email = self.entry_email.get().strip()
        category = self.entry_category.get().strip()

        success, message = self.manager.add_contact(name, phone, email, category)

        if success:
            messagebox.showinfo("Успех", message)
            self._clear_add_form()
            self.refresh_contact_list()
        else:
            messagebox.showerror("Ошибка", message)

    def _search_contacts_gui(self) -> None:
        """Выполняет нечёткий поиск."""
        query = self.entry_search.get().strip()
        if not query:
            messagebox.showwarning("Предупреждение", "Введите поисковый запрос")
            return

        results = self.manager.fuzzy_search(query)
        self._display_search_results(query, results)

    def _display_search_results(self, query: str, results: List[Tuple[Contact, float]]) -> None:
        """Отображает результаты поиска (без процента схожести)."""
        self.result_text.delete(1.0, tk.END)

        # Определение типа поиска
        has_digits = bool(re.search(r'\d', query))
        is_phone_search = has_digits and len(re.sub(r'[^\d]', '', query)) >= 3
        search_type = "по номеру телефона" if is_phone_search else "по имени и email"

        self.info_label.config(text=f"Поиск: '{query}' → {search_type}")
        self._update_history_combo()

        if not results:
            self.result_text.insert(tk.END, "Контакты не найдены\n\n", 'header')
            self.result_text.insert(tk.END, f"По запросу: ", 'note')
            self.result_text.insert(tk.END, f"'{query}'\n", 'contact_name')
            self.result_text.insert(tk.END, "\nПопробуйте изменить запрос", 'note')
            self.stats_label.config(text="Результатов: 0")
            return

        # Заголовок
        self.result_text.insert(tk.END, "РЕЗУЛЬТАТЫ ПОИСКА\n", 'header')
        self.result_text.insert(tk.END, "─" * 60 + "\n", 'separator')
        self.result_text.insert(tk.END, f"Запрос: ", 'subheader')
        self.result_text.insert(tk.END, f"'{query}'\n", 'contact_name')
        self.result_text.insert(tk.END, f"Тип поиска: ", 'subheader')
        self.result_text.insert(tk.END, f"{search_type}\n", 'contact_name')
        self.result_text.insert(tk.END, "─" * 60 + "\n\n", 'separator')

        # Результаты (без процента схожести)
        for idx, (contact, _) in enumerate(results, 1):
            self.result_text.insert(tk.END, f"  {idx}. ", 'index')
            self.result_text.insert(tk.END, f"{contact.name}\n", 'contact_name')

            self.result_text.insert(tk.END, f"      Телефон: ", 'note')
            self.result_text.insert(tk.END, f"{self._format_phone(contact.phone)}\n", 'contact_phone')

            if contact.email:
                self.result_text.insert(tk.END, f"      Email: ", 'note')
                self.result_text.insert(tk.END, f"{contact.email}\n", 'contact_email')

            if contact.category and contact.category != "Без категории":
                self.result_text.insert(tk.END, f"      Категория: ", 'note')
                self.result_text.insert(tk.END, f"{contact.category}\n", 'contact_name')

            if idx < len(results):
                self.result_text.insert(tk.END, "      " + "·" * 50 + "\n", 'separator')
            else:
                self.result_text.insert(tk.END, "\n", 'separator')

        self.stats_label.config(text=f"Найдено контактов: {len(results)}")

    def _update_history_combo(self) -> None:
        """Обновляет список истории поиска."""
        self.history_combo['values'] = self.manager.search_history
        if self.manager.search_history:
            self.history_var.set(self.manager.search_history[0])

    def _load_from_history(self) -> None:
        """Загружает запрос из истории поиска."""
        query = self.history_var.get()
        if query:
            self.entry_search.delete(0, tk.END)
            self.entry_search.insert(0, query)
            self._search_contacts_gui()

    def _show_all_contacts(self) -> None:
        """Отображает все контакты в области результатов."""
        contacts = self.manager.get_all_contacts(self.current_sort)

        self.result_text.delete(1.0, tk.END)
        self.info_label.config(text="Показаны все контакты в базе данных")
        self.stats_label.config(text=f"Всего контактов: {len(contacts)}")

        if not contacts:
            self.result_text.insert(tk.END, "Список контактов пуст\n\n", 'header')
            return

        self.result_text.insert(tk.END, "ВСЕ КОНТАКТЫ\n", 'header')
        self.result_text.insert(tk.END, "═" * 60 + "\n", 'separator')
        self.result_text.insert(tk.END, f"Сортировка: {self.sort_var.get()}\n\n", 'note')

        for idx, contact in enumerate(contacts, 1):
            self.result_text.insert(tk.END, f"  {idx:2d}. ", 'index')
            self.result_text.insert(tk.END, f"{contact.name}\n", 'contact_name')

            self.result_text.insert(tk.END, f"      Телефон: ", 'note')
            self.result_text.insert(tk.END, f"{self._format_phone(contact.phone)}\n", 'contact_phone')

            if contact.email:
                self.result_text.insert(tk.END, f"      Email: ", 'note')
                self.result_text.insert(tk.END, f"{contact.email}\n", 'contact_email')

            if contact.category and contact.category != "Без категории":
                self.result_text.insert(tk.END, f"      Категория: ", 'note')
                self.result_text.insert(tk.END, f"{contact.category}\n", 'contact_name')

            if idx < len(contacts):
                self.result_text.insert(tk.END, "      " + "·" * 50 + "\n", 'separator')

    @staticmethod
    def _format_phone(phone: str) -> str:
        """Форматирует номер телефона в читаемый вид."""
        clean = re.sub(r'[^\d]', '', phone)
        if len(clean) == 11 and clean.startswith('7'):
            return f"+7 ({clean[1:4]}) {clean[4:7]}-{clean[7:9]}-{clean[9:11]}"
        elif len(clean) == 10:
            return f"+7 ({clean[0:3]}) {clean[3:6]}-{clean[6:8]}-{clean[8:10]}"
        else:
            return phone

    def _export_contacts(self) -> None:
        """Экспортирует контакты в файл."""
        if not self.manager.contacts:
            messagebox.showwarning("Предупреждение", "Нет контактов для экспорта")
            return

        filename = filedialog.asksaveasfilename(
            title="Сохранить контакты",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialdir=Config.EXPORT_DIR
        )

        if filename:
            success, message = self.manager.export_contacts(os.path.basename(filename))
            if success:
                messagebox.showinfo("Успех", message)
            else:
                messagebox.showerror("Ошибка", message)

    def _import_contacts(self) -> None:
        """Импортирует контакты из файла."""
        filename = filedialog.askopenfilename(
            title="Выберите файл для импорта",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialdir=Config.EXPORT_DIR
        )

        if filename:
            success, message = self.manager.import_contacts(filename)
            if success:
                messagebox.showinfo("Успех", message)
                self.refresh_contact_list()
            else:
                messagebox.showerror("Ошибка", message)

    def _show_statistics(self) -> None:
        """Показывает диалог со статистикой."""
        StatisticsDialog(self.root, self.manager)


# ============================================================================
# ТОЧКА ВХОДА
# ============================================================================

def main() -> None:
    """
    Точка входа в приложение.
    """
    root = tk.Tk()
    app = ContactManagerGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()