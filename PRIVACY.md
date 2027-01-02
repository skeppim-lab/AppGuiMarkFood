# Privacy

GuiMarkFood runs on your computer. This page explains what it stores and how to delete it. It is a description of the software, not legal advice.

## What is stored

| Information | Where |
| --- | --- |
| Supplier name, tax ID, phone, email and notes | Database |
| Name of the person responsible for a production order, and order notes | Database: in the order, and the name also in the movement log |
| Purchases, lots, recipes, products and sales. Sales do not record customers | Database |
| Recipe images and PDFs sent to OCR | `data/recetas/` |

The database is `data/guimarkfood.sqlite3`, unless `GUIMARKFOOD_DATA` or `GUIMARKFOOD_DATABASE` sets another location. Nothing is encrypted, and there is no login: anyone who can use the computer or reach the application can read it.

The browser keeps only a session cookie for one-time messages. There is no analytics or advertising. The console shows the address of each visited page, which can include search text.

## What leaves the computer

Nothing by default. If you configure alert email and press the send button, the message includes product, ingredient and lot names, pending tasks and supplier names. It is delivered through the email server you chose.

## How to see, correct and delete information

- **See and correct:** supplier details can be viewed and edited in **Compras → Proveedores**. The person responsible can be changed only while the order is pending.
- **Suppliers:** they cannot be deleted from the interface. Edit the supplier, replace the name with a neutral one and clear the other fields.
- **Person responsible:** the name cannot be removed from confirmed orders or the movement log from the interface. Use a role, such as "Kitchen", instead of a name.
- **Uploaded recipes:** delete the files in `data/recetas/`. Text saved in a recipe must be edited there.
- **Everything:** stop the application and delete the database file and `data/recetas/`. Delete your backups too. An empty database is created at the next start.

Information is kept until you delete it. Overwritten details can remain recoverable inside the database file and in old backups.

## Recommendations

- Enter only what you need, and avoid personal details in notes and recipes.
- Protect the computer with a password and disk encryption.
- Never publish the `data/` folder or attach it to an issue.

If you use the application with information about real people, you are normally responsible for how it is used and protected.
