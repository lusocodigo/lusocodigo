-- Configuração automática de edição, comentários e servidor de linguagem para LusoCódigo (.luso)
vim.bo.commentstring = "; %s"
vim.bo.expandtab = true
vim.bo.shiftwidth = 4
vim.bo.tabstop = 4

local function resolver_comando_servidor()
  if vim.fn.executable("lusocodigo-editor") == 1 then
    return { "lusocodigo-editor" }
  end
  for _, py in ipairs({ "py", "python3", "python" }) do
    if vim.fn.executable(py) == 1 then
      return { py, "-m", "lusocodigo.ferramentas.servidor_editor" }
    end
  end
  return nil
end

local comando = resolver_comando_servidor()
if comando then
  local raiz = vim.fs.root(0, { "pyproject.toml", ".git" }) or vim.fn.getcwd()
  vim.lsp.start({
    name = "lusocodigo-editor",
    cmd = comando,
    root_dir = raiz,
  })

  -- Formata e corrige ortografia automaticamente ao guardar o ficheiro .luso
  vim.api.nvim_create_autocmd("BufWritePre", {
    buffer = 0,
    callback = function()
      vim.lsp.buf.format({ async = false, timeout_ms = 2000 })
    end,
  })
end
