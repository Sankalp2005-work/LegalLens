function send(openaiApiKey, stripeSecretKey, githubTokens) {
  shareKey(openaiApiKey)
  console.log(stripeSecretKey)
  rotateOnRateLimit(githubTokens)
  cache.put(key, fetch("https://maps.googleapis.com/maps/api/geocode/json"))
}
