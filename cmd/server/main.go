package main

import (
	"database/sql"
	"encoding/json"
	"log"
	"net/http"
	"os"

	_ "github.com/ncruces/go-sqlite3/driver"
)

func env(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func main() {
	db, err := sql.Open("sqlite3", "file:"+env("BEANPOST_DB", "run/new.db"))
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()

	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(map[string]bool{"ok": true})
	})

	addr := "127.0.0.1:" + env("PORT", "8081")
	log.Printf("new on %s", addr)
	log.Fatal(http.ListenAndServe(addr, mux))
}
