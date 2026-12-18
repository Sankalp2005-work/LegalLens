// SPDX-License-Identifier: MIT OR GPL-3.0-only
function submit(authToken) {
  console.log("Starting request")
  return fetch("/api", {headers: {Authorization: authToken}})
}
