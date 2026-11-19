-- Un database e un utente per sito. Sostituisci CAMBIAMI con una password casuale lunga.
CREATE DATABASE `db_farmacia` CHARACTER SET utf8mb4;
CREATE USER 'u_farmacia'@'localhost' IDENTIFIED BY 'CAMBIAMI';
-- Gli underscore nel nome del database vanno ESCAPATI nel GRANT: in un GRANT "_" è un jolly.
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, ALTER, INDEX, REFERENCES
   ON `db\_farmacia`.* TO 'u_farmacia'@'localhost';
