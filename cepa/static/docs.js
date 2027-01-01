/* All schema, font, validation and operation requests stay on this origin. */
SwaggerUIBundle({
  url:'/openapi.json',
  dom_id:'#swagger-ui',
  presets:[SwaggerUIBundle.presets.apis],
  layout:'BaseLayout',
  filter:true,deepLinking:true,showExtensions:true,showCommonExtensions:true,
  validatorUrl:null, queryConfigEnabled:false, persistAuthorization:false,
  requestInterceptor:req=>{
    if(new URL(req.url,location.href).origin!==location.origin)throw new Error('Use a local endpoint.')
    return req
  }
})
