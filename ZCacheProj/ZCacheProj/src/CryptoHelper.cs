using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace ZCacheProj
{
    /// <summary>
    /// 密码学哈希摘要、对称加密（DES / Rijndael AES-128）与 HTTP/URL 安全编码工具类。
    /// </summary>
    public class CryptoHelper
    {
        private const string DefaultKey = "!@#ASD12";
        /// <summary>
        /// 获取内置 8 字节默认密钥（仅限本地调试与兼容测试使用，生产环境请传入独立高熵密钥）。
        /// </summary>
        public static string Key
        {
            get
            {
                return DefaultKey;
            }
        }
        /// <summary>
        /// 将 URL 查询参数值中的半角保留符号（+、=、&amp;、?）替换为全角符号，防止参数解析截断。
        /// </summary>
        /// <param name="UrlParam">原始 URL 参数值字符串。</param>
        /// <returns>替换全角符号后的参数字符串。</returns>
        public static string UrlParamUrlEncodeRun(string UrlParam)
        {
            UrlParam = UrlParam.Replace("+", "＋");
            UrlParam = UrlParam.Replace("=", "＝");
            UrlParam = UrlParam.Replace("&", "＆");
            UrlParam = UrlParam.Replace("?", "？");
            return UrlParam;
        }
        /// <summary>
        /// 将经过 <see cref="UrlParamUrlEncodeRun"/> 转义的全角符号（＋、＝、＆、？）还原为标准半角符号。
        /// </summary>
        /// <param name="UrlParam">包含全角转义符的参数字符串。</param>
        /// <returns>还原后的原始参数字符串。</returns>
        public static string UrlParamUrlDecodeRun(string UrlParam)
        {
            UrlParam = UrlParam.Replace("＋", "+");
            UrlParam = UrlParam.Replace("＝", "=");
            UrlParam = UrlParam.Replace("＆", "&");
            UrlParam = UrlParam.Replace("？", "?");
            return UrlParam;
        }

        /// <summary>
        /// 按指定字符集名称对字符串进行编码并计算 32 位小写十六进制 MD5 摘要。
        /// </summary>
        /// <param name="source">待计算摘要的源字符串。</param>
        /// <param name="encoding">字符编码名称（例如 "utf-8"、"gb2312"）。</param>
        /// <returns>32 位小写十六进制 MD5 摘要字符串。</returns>
        public static string MD5_Encrypt(string source, string encoding)
        {
            return MD5_Encrypt(source, string.Empty, Encoding.GetEncoding(encoding));
        }
        /// <summary>
        /// 使用当前操作系统默认 ANSI 代码页（<see cref="Encoding.Default"/>）计算字符串的 32 位小写 MD5 摘要。
        /// 跨平台场景建议优先使用固定 UTF-8 编码的 <see cref="ToMd5Hash(string)"/>。
        /// </summary>
        /// <param name="source">待计算摘要的源字符串。</param>
        /// <returns>32 位小写十六进制 MD5 摘要字符串。</returns>
        public static string MD5_Encrypt(string source)
        {
            return MD5_Encrypt(source, string.Empty, Encoding.Default);
        }
        /// <summary>
        /// 按指定的 <see cref="Encoding"/> 实例计算字符串的 32 位小写十六进制 MD5 摘要。
        /// </summary>
        /// <param name="source">待计算摘要的源字符串。</param>
        /// <param name="encoding">字符编码实例。</param>
        /// <returns>32 位小写十六进制 MD5 摘要字符串。</returns>
        public static string MD5_Encrypt(string source, Encoding encoding)
        {
            return MD5_Encrypt(source, string.Empty, encoding);
        }
        /// <summary>
        /// 在源字符串末尾追加自定义盐值（<paramref name="addKey"/>）后，按指定编码计算 32 位小写十六进制 MD5 摘要。
        /// </summary>
        /// <param name="source">待计算摘要的源字符串。</param>
        /// <param name="addKey">附加在末尾的盐值字符串（为空时不附加）。</param>
        /// <param name="encoding">字符编码实例。</param>
        /// <returns>32 位小写十六进制 MD5 摘要字符串。</returns>
        public static string MD5_Encrypt(string source, string addKey, Encoding encoding)
        {
            if (addKey.Length > 0)
            {
                source += addKey;
            }
            byte[] bytes = encoding.GetBytes(source);
            return MD5_Encrypt(bytes);
        }

        /// <summary>
        /// 计算字节数组的 32 位小写十六进制 MD5 摘要。
        /// </summary>
        /// <param name="bytes">输入原始字节数组。</param>
        /// <returns>32 位小写十六进制 MD5 摘要字符串。</returns>
        public static string MD5_Encrypt(byte[] bytes)
        {
            MD5 mD = new MD5CryptoServiceProvider();
            byte[] array = mD.ComputeHash(bytes);
            string text = null;
            for (int i = 0; i < array.Length; i++)
            {
                string text2 = array[i].ToString("x");
                if (text2.Length == 1)
                {
                    text2 = "0" + text2;
                }
                text += text2;
            }
            return text;
        }

        /// <summary>
        /// 按文本方式读取指定文件内容并计算其 UTF-8 编码的 32 位小写 MD5 哈希值（适用于文本类配置文件校验）。
        /// </summary>
        /// <param name="fileName">目标文本文件的路径。</param>
        /// <returns>文件存在时返回 32 位小写 MD5 字符串，不存在时返回空字符串。</returns>
        public static string ToFileMd5Hash(string fileName)
        {
            String hashMD5 = String.Empty;
            if (File.Exists(fileName))
            {
                FileInfo fi = new FileInfo(fileName);
                string str = "";
                using (var sr = fi.OpenText())
                {
                    str = sr.ReadToEnd();
                }
                hashMD5 = ToMd5Hash(str);
            }
            return hashMD5;
        }

        /// <summary>
        /// 按固定 UTF-8 编码计算字符串的 32 位小写十六进制 MD5 哈希值（推荐跨平台摘要计算首选）。
        /// </summary>
        /// <param name="str">待计算哈希的字符串。</param>
        /// <returns>32 位小写十六进制 MD5 字符串。</returns>
        public static string ToMd5Hash(string str)
        {
            return ToMd5Hash(Encoding.UTF8.GetBytes(str));
        }

        /// <summary>
        /// 计算字节数组的 32 位小写十六进制 MD5 哈希值（基于 <see cref="StringBuilder"/> 格式化输出）。
        /// </summary>
        /// <param name="bytes">输入原始字节数组。</param>
        /// <returns>32 位小写十六进制 MD5 字符串。</returns>
        public static string ToMd5Hash(byte[] bytes)
        {
            String hashMD5;

            //计算文件的MD5值
            MD5 calculator = MD5.Create();
            Byte[] buffer = calculator.ComputeHash(bytes);
            calculator.Clear();
            //将字节数组转换成十六进制的字符串形式
            StringBuilder stringBuilder = new StringBuilder();
            for (int i = 0; i < buffer.Length; i++)
            {
                stringBuilder.Append(buffer[i].ToString("x2"));
            }
            hashMD5 = stringBuilder.ToString();
            return hashMD5;
        }

        /// <summary>
        /// 使用固定二进制分隔符与内置盐值对用户密码进行复合 MD5 摘要计算（仅用于兼容旧版账号体系）。
        /// </summary>
        /// <param name="strpwd">原始明文密码字符串。</param>
        /// <returns>加盐后的 32 位小写十六进制 MD5 摘要。</returns>
        public static string RegUser_MD5_Pwd(string strpwd)
        {
            string s = "fdjf,jkgfkl";
            MD5 mD = new MD5CryptoServiceProvider();
            byte[] bytes = Encoding.Default.GetBytes(s);
            byte[] bytes2 = Encoding.Default.GetBytes(strpwd);
            byte[] array = new byte[bytes.Length + 4 + bytes2.Length];
            int i;
            for (i = 0; i < bytes2.Length; i++)
            {
                array[i] = bytes2[i];
            }
            array[i++] = 163;
            array[i++] = 172;
            array[i++] = 161;
            array[i++] = 163;
            for (int j = 0; j < bytes.Length; j++)
            {
                array[i] = bytes[j];
                i++;
            }
            byte[] array2 = mD.ComputeHash(array);
            string text = null;
            for (i = 0; i < array2.Length; i++)
            {
                string text2 = array2[i].ToString("x");
                if (text2.Length == 1)
                {
                    text2 = "0" + text2;
                }
                text += text2;
            }
            return text;
        }
        /// <summary>
        /// 使用指定 8 字节 ASCII 密钥对字符串执行 DES-CBC 对称加密，输出大写十六进制密文。
        /// </summary>
        /// <param name="source">待加密明文字符串（为空或 null 时返回 null）。</param>
        /// <param name="key">8 字节纯 ASCII 密钥（同时作为 Key 与 IV）。</param>
        /// <returns>大写十六进制（Hex）格式的密文字符串。</returns>
        public static string DES_Encrypt(string source, string key)
        {
            if (string.IsNullOrEmpty(source))
            {
                return null;
            }
            DESCryptoServiceProvider dESCryptoServiceProvider = new DESCryptoServiceProvider();
            byte[] bytes = Encoding.Default.GetBytes(source);
            dESCryptoServiceProvider.Key = Encoding.Default.GetBytes(key);
            dESCryptoServiceProvider.IV = Encoding.Default.GetBytes(key);
            MemoryStream memoryStream = new MemoryStream();
            CryptoStream cryptoStream = new CryptoStream(memoryStream, dESCryptoServiceProvider.CreateEncryptor(), CryptoStreamMode.Write);
            cryptoStream.Write(bytes, 0, bytes.Length);
            cryptoStream.FlushFinalBlock();
            StringBuilder stringBuilder = new StringBuilder();
            byte[] array = memoryStream.ToArray();
            for (int i = 0; i < array.Length; i++)
            {
                byte b = array[i];
                stringBuilder.AppendFormat("{0:X2}", b);
            }
            stringBuilder.ToString();
            return stringBuilder.ToString();
        }
        /// <summary>
        /// 使用内置默认密钥 <see cref="Key"/> 对字符串执行 DES 对称加密，输出大写十六进制密文。
        /// </summary>
        /// <param name="source">待加密明文字符串。</param>
        /// <returns>大写十六进制（Hex）格式的密文字符串。</returns>
        public static string DES_Encrypt(string source)
        {
            return CryptoHelper.DES_Encrypt(source, DefaultKey);
        }
        /// <summary>
        /// 使用内置默认密钥 <see cref="Key"/> 解密十六进制格式的 DES 密文字符串。
        /// </summary>
        /// <param name="source">十六进制（Hex）格式的 DES 密文。</param>
        /// <returns>解密还原后的明文字符串。</returns>
        public static string DES_Decrypt(string source)
        {
            return CryptoHelper.DES_Decrypt(source, DefaultKey);
        }

        /// <summary>
        /// 使用指定 8 字节 ASCII 密钥与初始化向量解密十六进制格式的 DES 密文字符串。
        /// </summary>
        /// <param name="source">十六进制（Hex）格式的 DES 密文（为空或 null 时返回 null）。</param>
        /// <param name="key">8 字节纯 ASCII 密钥（为空时回退至默认密钥）。</param>
        /// <param name="iv">8 字节纯 ASCII 初始化向量（留空时默认复用 <paramref name="key"/>）。</param>
        /// <returns>解密还原后的明文字符串。</returns>
        public static string DES_Decrypt(string source, string key, string iv = "")
        {
            if (string.IsNullOrEmpty(key))
            {
                key = DefaultKey;
            }
            if (string.IsNullOrWhiteSpace(iv))
            {
                iv = key;
            }
            if (string.IsNullOrEmpty(source))
            {
                return null;
            }
            DESCryptoServiceProvider dESCryptoServiceProvider = new DESCryptoServiceProvider();
            byte[] array = new byte[source.Length / 2];
            for (int i = 0; i < source.Length / 2; i++)
            {
                int num = Convert.ToInt32(source.Substring(i * 2, 2), 16);
                array[i] = (byte)num;
            }
            dESCryptoServiceProvider.Key = Encoding.UTF8.GetBytes(key);
            dESCryptoServiceProvider.IV = Encoding.UTF8.GetBytes(iv);
            MemoryStream memoryStream = new MemoryStream();
            CryptoStream cryptoStream = new CryptoStream(memoryStream, dESCryptoServiceProvider.CreateDecryptor(), CryptoStreamMode.Write);
            cryptoStream.Write(array, 0, array.Length);
            cryptoStream.FlushFinalBlock();
            new StringBuilder();
            return Encoding.Default.GetString(memoryStream.ToArray());
        }

        /// <summary>
        /// 基于 Rijndael（AES-128 CBC）算法与 UTF-8 编码对明文进行对称加密，返回 Base64 格式密文。
        /// </summary>
        /// <param name="toEncrypt">待加密的 UTF-8 明文字符串。</param>
        /// <param name="privateKey">16 字节 UTF-8 密钥（128-bit）。</param>
        /// <param name="privateIv">16 字节 UTF-8 初始化向量（IV）。</param>
        /// <returns>Base64 编码的密文字符串。</returns>
        public static string DES16_Encrypt(string toEncrypt, string privateKey, string privateIv)
        {
            SymmetricAlgorithm des = Rijndael.Create();
            byte[] inputByteArray = Encoding.UTF8.GetBytes(toEncrypt);//得到需要加密的字节数组
            des.Key = Encoding.UTF8.GetBytes(privateKey);//设置密钥及密钥向量
            des.IV = Encoding.UTF8.GetBytes(privateIv);
            MemoryStream ms = new MemoryStream();
            CryptoStream cs = new CryptoStream(ms, des.CreateEncryptor(), CryptoStreamMode.Write);
            cs.Write(inputByteArray, 0, inputByteArray.Length);
            cs.FlushFinalBlock();
            byte[] cipherBytes = ms.ToArray();//得到加密后的字节数组
            cs.Close();
            ms.Close();
            return Convert.ToBase64String(cipherBytes);
        }

        /// <summary>
        /// 基于 Rijndael（AES-128 CBC）算法解密 Base64 格式密文；密钥不匹配或密文损坏时静默返回 null。
        /// </summary>
        /// <param name="toDecrypt">Base64 编码的密文字符串。</param>
        /// <param name="privateKey">16 字节 UTF-8 密钥（128-bit）。</param>
        /// <param name="privateIv">16 字节 UTF-8 初始化向量（IV）。</param>
        /// <returns>解密后的 UTF-8 明文字符串；解密异常时返回 null。</returns>
        public static string DES16_Decrypt(string toDecrypt, string privateKey, string privateIv)
        {
            byte[] bKey = Encoding.UTF8.GetBytes(privateKey);
            byte[] bIV = Encoding.UTF8.GetBytes(privateIv);
            byte[] byteArray = Convert.FromBase64String(toDecrypt);

            string decrypt = null;
            Rijndael aes = Rijndael.Create();
            try
            {
                using (MemoryStream mStream = new MemoryStream())
                {
                    using (CryptoStream cStream = new CryptoStream(mStream, aes.CreateDecryptor(bKey, bIV), CryptoStreamMode.Write))
                    {
                        cStream.Write(byteArray, 0, byteArray.Length);
                        cStream.FlushFinalBlock();
                        decrypt = Encoding.UTF8.GetString(mStream.ToArray());
                    }
                }
            }
            catch { }
            aes.Clear();

            return decrypt;
        }

        /// <summary>
        /// 按 UTF-8 编码计算输入字符串的 40 位小写十六进制 SHA-1 摘要。
        /// </summary>
        /// <param name="source">待计算摘要的源字符串。</param>
        /// <returns>40 位小写十六进制 SHA-1 摘要字符串。</returns>
        public static string SHA1_Encrypt(string source)
        {
            byte[] bytes = Encoding.UTF8.GetBytes(source);
            SHA1CryptoServiceProvider sHa1CryptoServiceProvider = new SHA1CryptoServiceProvider();
            byte[] value = sHa1CryptoServiceProvider.ComputeHash(bytes);
            sHa1CryptoServiceProvider.Clear();
            string text = BitConverter.ToString(value);
            text = text.Replace("-", "");
            return text.ToLower();
        }

        /// <summary>
        /// 将字符串按 UTF-8 转为 HTTP/URL 传输安全的紧凑 Base64 格式（映射规则：+ → ~，/ → @，= → $）。
        /// </summary>
        /// <param name="source">待编码的源字符串（null 或空串返回空字符串）。</param>
        /// <returns>URL 查询参数安全的自定义 Base64 字符串。</returns>
        public static string HttpBase64Encode(string source)
        {
            if (source == null || source.Length == 0)
            {
                return "";
            }
            string text = Convert.ToBase64String(Encoding.UTF8.GetBytes(source));
            text = text.Replace("+", "~");
            text = text.Replace("/", "@");
            return text.Replace("=", "$");
        }
        /// <summary>
        /// 将经过 <see cref="HttpBase64Encode"/> 编码的紧凑 Base64 字符串（~、@、$）解码还原为原始 UTF-8 字符串。
        /// </summary>
        /// <param name="source">自定义 URL 安全 Base64 字符串（null 或空串返回空字符串）。</param>
        /// <returns>解码还原后的 UTF-8 明文字符串。</returns>
        public static string HttpBase64Decode(string source)
        {
            if (source == null || source.Length == 0)
            {
                return "";
            }
            string text = source.Replace("~", "+");
            text = text.Replace("@", "/");
            text = text.Replace("$", "=");
            return Encoding.UTF8.GetString(Convert.FromBase64String(text));
        }
    }
}
