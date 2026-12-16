using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

namespace ZCacheProj
{
    /// <summary>
    /// 运行时路径与常用哈希计算辅助工具类。
    /// </summary>
    public static class MathUtils
    {
        private static string _runtimePath;
        /// <summary>
        /// 获取并缓存当前应用程序域的运行时基目录路径（ApplicationBase）。
        /// </summary>
        public static string RuntimePath
        {
            get
            {
                return _runtimePath ?? (_runtimePath = AppDomain.CurrentDomain.SetupInformation.ApplicationBase);
            }
        }

        /// <summary>
        /// 按 UTF-8 编码计算字符串的 32 位小写十六进制 MD5 摘要。
        /// </summary>
        /// <param name="str">待计算摘要的源字符串。</param>
        /// <returns>32 位小写十六进制 MD5 字符串。</returns>
        public static string ToHexMd5Hash(string str)
        {
            return CryptoHelper.ToMd5Hash(str);
        }
    }
}
