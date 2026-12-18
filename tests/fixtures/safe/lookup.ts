import api from "axios"

function lookup() {
  return api.get("https://maps.googleapis.com/maps/api/geocode/json")
}
